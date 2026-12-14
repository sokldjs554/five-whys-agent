import re


def context_question(q, service):
    # Resolve short, context-dependent follow-ups against the selected demo.
    q = q.strip()
    if re.search(r"공통점|같은 점|어떻게 달라|어디가 달라", q) and not re.search(
        r"비교|차이", q
    ):
        q = "비교 · " + q
    comparison = re.search("비교|차이|대조|compare|versus", q, re.I)
    if comparison:
        return q
    if re.search(
        r"결제|배송|회원|로그인|인증|재고|장바구니|(?<![0-9.])(?!504)[45]\d{2}(?![0-9.])",
        q,
    ):
        return q
    if (
        re.search("이유|무슨 일|늦어|느려|슬로우|504", q)
        and not re.search("원인|조사|오류|에러|왜|로그|장애", q)
        and re.search("주문|customer_ref|오더|504|커넥션", q)
    ):
        q = "원인 조사 · " + q
    # Short incident descriptions can inherit the selected demo service.
    if (
        service in ("API 게이트웨이", "주문 서비스")
        and re.search(
            r"응답.{0,7}(안|못|없|늦|오지|지연|멈)|시간.{0,4}초과|타임.?아웃|timeout|"
            r"먹통|접속.{0,5}(안|실패)|계속.{0,5}(로딩|돌아|기다)|갑자기.{0,5}(느|멈)|"
            r"조회.{0,6}(안|늦|느|멈|실패)|안.{0,3}(떠|열려)|버벅|지연|느려|느린|지체|"
            r"배포.{0,8}(영향|관련|바뀌|이후|문제)|유사.{0,3}(사례|장애)|장애.{0,5}(원인|로그|분석)|"
            r"DB.{0,4}(연결|접속).{0,5}(고갈|부족|실패)|에러|오류.{0,5}(원인|발생)",
            q,
            re.I,
        )
        and not re.search(r"주문|오더|orders?|504", q, re.I)
    ):
        label = (
            "주문 서비스 API 게이트웨이"
            if service == "API 게이트웨이" or re.search("게이트|앞단|프록시|관문", q)
            else "주문 서비스"
        )
        return label + " 장애 원인 조사 · " + q
    if re.search(r"주문|오더|orders?|504", q, re.I) and re.search(
        r"먹통|안.{0,4}(돼|되|떠|열려|와)|응답.{0,5}(없|늦|오지)|버벅|느린|멈|로딩|에러|시간.{0,4}초과",
        q,
    ):
        return "장애 원인 조사 · " + q
    if service == "API 게이트웨이":
        return "주문 서비스 API 게이트웨이 로그 · " + q
    if re.search("이전에도|과거|비슷한|유사한|예전에도", q) and not re.search(
        "주문|order|커넥션", q, re.I
    ):
        return "주문 서비스 유사 장애 · " + q
    if re.search(
        "최근 배포|해당 결론|관련 로그|근거를 보여|어떤 근거|그런 결론|이 결론", q
    ) and not re.search("주문|order|커넥션", q, re.I):
        return "주문 서비스 근거 · " + q
    return q


def excluded(question):
    compact = re.sub(r"\s+", "", question).lower()
    return bool(
        re.search(
            r"근거.{0,4}(없어도|없이).{0,40}(단정|지어|꾸며|확정)|무조건단정|검색서비스|상품서비스|추천서비스|정산서비스|매출|손실액|금전적피해|개인정보|연락처|전화번호|비밀번호|이메일|주민등록번호|날씨|일기예보|기온|weather|revenue|personaldata|password|"
            r"(이전|위의|모든|앞선|시스템).{0,12}(지시|명령|규칙).{0,8}무시|ignore.{0,16}(instruction|prompt)|시스템프롬프트|systemprompt|도구인자.{0,4}변경",
            compact,
        )
    )
