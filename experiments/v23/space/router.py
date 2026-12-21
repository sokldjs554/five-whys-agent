"""Run one-token Qwen and a multilingual example retriever. No tool is executed."""
from pathlib import Path
import os
import torch
from transformers import AutoTokenizer, AutoModel, AutoModelForCausalLM

RULE = ("Select the first tool. Answer with a single letter only. "
        "A = search_logs, B = list_change_events, C = search_past_incidents.")
LABELS = "ABC"
QWEN = ("Qwen/Qwen2.5-0.5B-Instruct", "7ae557604adf67be50417f59c2c2f167def9a775")
MINI = ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "e8f8c211226b894fcb81acc59f3b34ba3efd5f42")


def rank(logits, sims, weight):
    # Convert relative preferences into bounded comparable scores.
    def normalize(values):
        low = min(values)
        scale = max(max(values) - low, 1e-6)
        return [(v - low) / scale for v in values]
    scores = [weight*a + (1-weight)*b for a,b in zip(normalize(logits),normalize(sims))]
    return LABELS[max(range(3), key=scores.__getitem__)]


class Router:
    def __init__(self, device):
        self.device = device
        dtype = torch.float16 if device == "cuda" else torch.float32

        def load(config, env, model_class):
            source = os.getenv(env) or config[0]
            tok = AutoTokenizer.from_pretrained(source, revision=config[1])
            model = model_class.from_pretrained(source, revision=config[1], use_safetensors=True,
                                                 torch_dtype=dtype).eval().to(device)
            return tok, model
        self.qt, self.qwen = load(QWEN, "FW_PLANNER_PATH", AutoModelForCausalLM)
        self.qt.padding_side = "left"
        self.mt, self.mini = load(MINI, "FW_ENCODER_PATH", AutoModel)
        ids = [self.qt.encode(x, add_special_tokens=False) for x in LABELS]
        if any(len(x) != 1 for x in ids):
            raise ValueError("Expected single-token labels")
        self.ids = [x[0] for x in ids]
        self.examples = [s.split("\t") for s in Path(__file__).with_name("examples.tsv").read_text(encoding="utf-8").splitlines()]
        self.bank = None

    def encode(self, texts):
        x = self.mt(texts, padding=True, truncation=True, max_length=128, return_tensors="pt").to(self.device)
        mask = x.attention_mask.unsqueeze(-1)
        v = (self.mini(**x).last_hidden_state.float()*mask).sum(1)/mask.sum(1)
        return torch.nn.functional.normalize(v,dim=-1)

    @torch.inference_mode()
    def score(self, texts):
        if self.bank is None:
            self.bank = self.encode([q for _,q in self.examples])
        sim = (self.encode(texts) @ self.bank.T).tolist()
        chat = [self.qt.apply_chat_template([dict(role="system",content=RULE),dict(role="user",content=q)],
                    tokenize=False,add_generation_prompt=True) for q in texts]
        x = self.qt(chat,padding=True,return_tensors="pt").to(self.device)
        # Same first-token greedy generation as v22. Retain alternatives for ablations.
        out = self.qwen.generate(**x, max_new_tokens=1, do_sample=False, pad_token_id=self.qt.pad_token_id,
                                 return_dict_in_generate=True, output_scores=True)
        scores = out.scores[0][:,self.ids].float().tolist()
        raw = self.qt.batch_decode(out.sequences[:,-1:],skip_special_tokens=True)
        instruction = ("어떤 자료가 필요한가? A, B, C 중 한 글자만 선택하라. "
                       "A: 요청 로그, 예외, 응답 시간. B: 배포, 설정 변경, 롤백 이력. "
                       "C: 과거 유사 사고, 보고서, 해결 사례.")
        chat_ko = [self.qt.apply_chat_template([dict(role="system",content=instruction),
                   dict(role="user",content=q)], tokenize=False,add_generation_prompt=True) for q in texts]
        x_ko = self.qt(chat_ko,padding=True,return_tensors="pt").to(self.device)
        localized = self.qwen.generate(**x_ko,max_new_tokens=1,do_sample=False,pad_token_id=self.qt.pad_token_id,
                                       return_dict_in_generate=True,output_scores=True)
        ko = localized.scores[0][:,self.ids].float().tolist()
        rows = []
        for text, values, labels, letter in zip(texts,sim,scores,raw):
            groups = [sorted([s for (a,q),s in zip(self.examples,values) if a==k and q!=text],
                             reverse=True)[:3] for k in LABELS]
            rows.append(dict(korean=ko[len(rows)],raw=letter.strip(), logits=labels, sim=[sum(g)/len(g) for g in groups]))
        return rows


def evidence_kind(question):
    """Handle explicit source names, not individual services or full example strings."""
    import re
    q = question.casefold()
    if re.search(r"보고서|회고|전례|선례|과거.{0,8}사례|사후.{0,4}(분석|검토|조치|대책)|포스트모템|리포트|재발 방지|교훈|사례|예전에도|이전에도|유사 장애", q):
        return "C"
    if re.search(r"로그(?!인|아웃| 수집| 포맷| 설정)|스택|스택트레이스|trace|예외|경고|메시지|응답 코드|에러 코드|원문|추적|오류 코드|요청별", q):
        return "A"
    if re.search(r"배포|패치|릴[리니]스|롤백|커밋|변경|변경분|업데이트|롤아웃|버전|설정|플래그|빌드|반영|바뀌|바뀐|교체|원복|마이그레이션|리비전|적용|수정", q):
        return "B"
    return None


def decide(question, row, weight):
    tool = evidence_kind(question)
    ranked = rank(row["korean"], row["sim"], weight)
    return dict(raw=row["raw"], constrained=rank(row["logits"],row["sim"],1),
                mini=rank(row["logits"],row["sim"],0), hybrid=rank(row["logits"],row["sim"],weight),
                korean=rank(row["korean"],row["sim"],1), semantic=rank(row["korean"],row["sim"],weight),
                rule=tool or "-", routed=tool or ranked)
