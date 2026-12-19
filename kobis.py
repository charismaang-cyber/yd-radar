# -*- coding: utf-8 -*-
"""영화 배급사 채우기 — ① 영화진흥위원회 통합전산망(KOBIS) 웹 화면(키 없음, 공식 API 아님) → ② 없으면 나무위키 정보상자.
   위키백과 분류·정보상자에 배급이 없어 «?» 로 남던 한국 영화(유령·1947 보스톤·천박사 퇴마 연구소…)를
   한국에서 등록된 공식 배급사로 채운다. 저작권 판정(NEW·KT알파·스튜디오 지니·콘텐츠판다)이 배급사로 갈리기 때문 (12-19).
   KOBIS 표기: (주)넥스트엔터테인먼트월드 · 케이티알파 · (주)케이티스튜디오지니 → config risk 의 넥스트엔터테인먼트월드·케이티·지니 로 잡힌다.
   옛 영화·작은 독립영화는 두 곳 다 배급사가 안 적혀 있기도 하다 → 그대로 «?».
   st["kobis"]["이름|연도"] = {d: 배급사(못 찾으면 ""), m: 물어본 때(분)} — 찾은 건 계속 쓰고, 못 찾은 건 30일 뒤 다시 묻는다."""
import re, html, time, urllib.error, urllib.parse, urllib.request
import yt

LIST = "https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieList.do"
DTL = "https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieDtl.do"
RETRY_DAYS = 30


def post(url, form):
    req = urllib.request.Request(url, urllib.parse.urlencode(form).encode(),
                                 {"User-Agent": yt.UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def norm(s):
    return re.sub(r"[\s\W_]+", "", (s or "").lower())


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def search(name, **form):
    """검색 첫 화면 → [{code, t: 영화명, y: 제작연도, nat: 제작국가, stat: 제작상태}]"""
    h = post(LIST, dict({"sMovName": name, "curPage": "1"}, **form))
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S):
        m = re.search(r"mstView\('movie','(\d+)'\)", tr)
        c = [txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if m and len(c) >= 8:
            t = re.search(r'title="([^"]*)"', tr)
            out.append({"code": m.group(1), "t": html.unescape(t.group(1)) if t else c[0], "y": c[3], "nat": c[4], "stat": c[7]})
    return out


def pick(rows, names):
    """이름이 같은 것(부제 앞부분만 같아도) 중 한국·개봉 작품 먼저"""
    want = {norm(x) for x in names} - {""}
    head = {norm(re.split(r"[:：]", x)[0]) for x in names} - {""}
    hit = [r for r in rows if norm(r["t"]) in want] or [r for r in rows if len(norm(r["t"])) >= 3 and norm(re.split(r"[:：]", r["t"])[0]) in head]
    hit.sort(key=lambda r: (r["nat"] != "한국", r["stat"] != "개봉"))
    return hit[0] if hit else None


def clean(s):
    s = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사", " ", html.unescape(s))
    s = re.sub(r"\([^)가-힣]*\)", " ", s)  # «씨제이 씨지브이(CJ CGV)» → 괄호 속 영어는 뺀다
    if re.search(r"[가-힣]", s):  # «씨제이이엔엠 CJ ENM Corp.» → 한글 이름만
        s = re.sub(r"\s+[A-Za-z][A-Za-z0-9&.,'()\- ]*$", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def dist(code):
    h = post(DTL, {"code": code, "sType": "", "titleYN": "Y", "etcParam": "", "isOuterReq": "false"})
    m = re.search(r"<dt[^>]*>\s*배급사\s*</dt>(.*?)(?=<dt|</dl>)", h, re.S)
    if not m:
        return ""
    ns = [clean(x) for x in re.findall(r"mstView\('company','\d*'\);return false;\"\s*>([^<]*)</a>", m.group(1))]
    return ", ".join(dict.fromkeys(n for n in ns if n))[:60]


def kobis(w, y, wait=.5):
    """KOBIS: 개봉연도 ±1 로 먼저, 없으면 제작연도 -2~+1 로"""
    names = list(dict.fromkeys([w["n"]] + list(w.get("names") or [])))
    forms = [{"sOpenYearS": y - 1, "sOpenYearE": y + 1}, {"sPrdtYearS": y - 2, "sPrdtYearE": y + 1}] if y else [{}]
    for f in forms:
        r = pick(search(w["n"], **f), names)
        if r:
            return dist(r["code"])
        time.sleep(wait)
    return ""


NAMU = "https://namu.wiki/w/"  # robots.txt 가 /w/ 는 허용
NAMU_D = re.compile(r"배급사\s+(.{2,80}?)\s+(?:개봉|공개|화면비|상영|수입|제공|촬영|러닝|관람|국가|언어|장르|감독|각본|출연|원작|등급|관객|스트리밍|제작)")
NAMU_Y = re.compile(r"(?:개봉|공개)일?\s+(\d{4})년")


def namu(w, y, wait=.5):
    """나무위키 «제목» · «제목(영화)» · «제목(연도년 영화)» 문서의 정보상자 배급사. 개봉·공개 연도가 ±1 로 맞아야 인정"""
    for t in dict.fromkeys([w["n"], w["n"] + "(영화)"] + ([f'{w["n"]}({y}년 영화)'] if y else [])):
        req = urllib.request.Request(NAMU + urllib.parse.quote(t), headers={"User-Agent": yt.UA, "Accept-Language": "ko-KR,ko;q=0.9"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                tx = txt(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                time.sleep(wait)
                continue
            raise
        m, yr = NAMU_D.search(tx), NAMU_Y.search(tx)
        if m and yr and (not y or abs(int(yr.group(1)) - y) <= 1):
            return ", ".join(dict.fromkeys(clean(x) for x in re.split(r"\s*[,/]\s*", m.group(1)) if clean(x)))[:60]
        time.sleep(wait)
    return ""


def find(w):
    """작품 → 배급사 (못 찾으면 "")"""
    y = int(w["y"]) if str(w.get("y")).isdigit() else None
    return kobis(w, y) or namu(w, y)


def fill(st, works, now, log, minutes=1.5):
    """배급사가 «?» 인 영화의 d 를 채운다(이번 회차 화면·저작권 판정에 바로 쓰임). 묻는 건 회차마다 minutes 분만"""
    c = st.setdefault("kobis", {})
    key = lambda w: f'{w["n"]}|{w.get("y")}'
    need = [w for w in works if w.get("k") in ("영화", "외화") and (w.get("d") or "?") == "?"]
    keep = {key(w) for w in need}
    for k in [k for k in c if k not in keep and not c[k]["d"]]:  # 못 찾은 기록 중 이제 필요 없는 것만 지운다
        del c[k]
    t0, done, bad = time.time(), 0, 0
    for w in need:
        e = c.get(key(w))
        if e is None or (not e["d"] and now - e["m"] >= RETRY_DAYS * 1440):
            if time.time() - t0 > minutes * 60 or bad >= 3:
                continue
            try:
                e = c[key(w)] = {"d": find(w), "m": now}
                done, bad = done + 1, 0
            except Exception as ex:
                bad += 1
                log(f"배급사(KOBIS) 못 물어봄 {w['n']}: {type(ex).__name__} {ex}")
                continue
        if e and e["d"]:
            w["d"] = e["d"]
    left = sum(1 for w in need if (w.get("d") or "?") == "?")
    log(f"배급사(KOBIS): 이번 {done}편 물어봄, 아직 모름 {left}편")
