"use client";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  ShieldCheck,
  Clock3,
  MessagesSquare,
} from "lucide-react";
import { api } from "../types";

type Pass = { code: string; cohort: "study" | "concurrent"; until: number };
export default function Participate() {
  const [group, setGroup] = useState(false),
    [consent, setConsent] = useState(false),
    [pending, setPending] = useState(true),
    [notice, setNotice] = useState(""),
    [row, setRow] = useState<Pass | null>(null);
  useEffect(() => {
    setGroup(new URLSearchParams(location.search).get("group") === "1");
    api<{ row: Pass | null }>("study")
      .then((x) => setRow(x.row))
      .catch(() =>
        setNotice("참여 상태를 불러오지 못했어요. 새로고침해 주세요."),
      )
      .finally(() => setPending(false));
  }, []);
  async function submit() {
    setPending(true);
    setNotice("");
    try {
      const x = await api<{ row: Pass | null }>("study", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          row
            ? { action: "leave" }
            : {
                action: "join",
                consent,
                cohort: group ? "concurrent" : "study",
              },
        ),
      });
      setRow(x.row);
      setConsent(false);
      if (!x.row)
        setNotice(
          "참여를 종료했습니다. 이후 질문은 이 참여 코드에 포함되지 않습니다.",
        );
    } catch {
      setNotice(
        "참여 상태를 저장하지 못했습니다. 일반 브라우저에서 쿠키를 허용한 뒤 다시 시도해 주세요.",
      );
    } finally {
      setPending(false);
    }
  }
  const together = row ? row.cohort === "concurrent" : group;
  return (
    <div className="app study">
      <main>
        <a href="/" className="studylogo">
          <span>5</span> Five Whys AI
        </a>
        <section>
          <p className="tag">
            <ShieldCheck size={17} />{" "}
            {together ? "동시 접속 실험" : "익명 사용성 평가"} · V20
          </p>
          <h1>
            {row ? "참여 코드가 준비됐어요" : "장애 조사 결과를 평가해 주세요"}
          </h1>
          <p>
            주문 서비스의 예제 로그와 과거 장애 보고서로 AI의 답변을 확인하는
            실험입니다.
          </p>
          {row && (
            <div className="pass">
              <small>이 브라우저의 참여 코드</small>
              <strong>{row.code.match(/.{4}/g)?.join(" · ")}</strong>
              <p>
                {new Date(row.until * 1000).toLocaleString("ko-KR", {
                  timeZone: "Asia/Seoul",
                })}{" "}
                KST까지 유효합니다. 코드는 로그인이나 기록 조회에 쓰이지
                않습니다.
              </p>
            </div>
          )}
          <ol>
            <li>
              <Clock3 />
              <div>
                <b>
                  {together
                    ? "약속한 시각에 질문 1건을 보내세요"
                    : "일상적인 한국어로 장애를 질문하세요"}
                </b>
                <p>
                  {together
                    ? "진행자가 안내한 시각까지 기다렸다가 한 번만 제출해 주세요."
                    : "예를 들어 “주문이 한참 멈췄는데 어떤 변경이 있었어?”처럼 물어보세요."}{" "}
                  무료 서버가 깨어날 때 1분 이상 걸릴 수 있어요.
                </p>
              </div>
            </li>
            <li>
              <MessagesSquare />
              <div>
                <b>근거를 열어 보고 별점을 남겨 주세요</b>
                <p>
                  결과 아래에서 1~5점을 선택하세요. 설명이 부족한 부분은
                  자유롭게 적어 주세요.
                </p>
              </div>
            </li>
          </ol>
          <div className="policy">
            <b>개인정보 및 참여 안내</b>
            <p>
              서비스 개선과 집계 검증을 위해 브라우저 식별용 쿠키(최대 1년),
              임의 참여 코드, 방문 및 요청 시각, 질문·답변·근거, 처리
              시간·오류와 선택한 별점·의견을 저장합니다. 첫 결과 열람 시각과
              자동 재시도 여부도 집계합니다. 같은 브라우저에서 제출한 일반
              질문도 참여 기간 7일 동안 이 평가에 포함됩니다.
            </p>
            <p>
              이름, 연락처, 고객 데이터, 실제 로그와 비밀 키는 입력하지 마세요.
              관리자가 원문을 검토하고 외부에는 집계만 공유합니다. 참여 종료
              후에도 이전 기록은 남습니다. 조사 기록에서 개별 질문과 피드백을
              휴지통으로 옮길 수 있으며 복구 사본은 유지됩니다.
            </p>
          </div>
          {!row && (
            <label>
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              위 내용을 확인했고 익명 평가 참여에 동의합니다.
            </label>
          )}
          {notice && <p role="status">{notice}</p>}
          {row ? (
            <>
              <a className="studygo" href="/">
                조사 시작하기 <ArrowRight size={19} />
              </a>
              <button className="endstudy" disabled={pending} onClick={submit}>
                이 브라우저의 참여 종료
              </button>
            </>
          ) : (
            <>
              <button
                className="studygo"
                disabled={pending || !consent}
                onClick={submit}
              >
                <Check size={19} />
                동의하고 참여 코드 받기
              </button>
              <a href="/" className="endstudy">
                참여하지 않고 일반 서비스 이용
              </a>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
