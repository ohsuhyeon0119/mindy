"""가상의 바깥 웹. 정보원(예매처, 장소·상품 검색, 웹 검색)의 항목을 실제로 열리는 페이지로 낸다.

에이전트의 도구(search_source, fetch_item, open_booking, select_option, confirm_booking)와 이 페이지는 같은 world.json 을 본다.
그래서 제안에 붙는 주소를 열면 에이전트가 읽은 바로 그 내용이 나오고, 예매 페이지는 에이전트가 잡아 두고 확정한 상태를 그대로 따라간다.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from mindy.agents.voice import kdate, won

SITES = {     # 정보원 묶음 → (사이트 이름, 강조색, 배경, 글자색)
    "listings": ("LIVESTAGE", "#ff3d6e", "#0f0f14", "#f4f4f6"),
    "places": ("동네지도", "#1f9d6b", "#f7f6f2", "#1c1c1a"),
    "web": ("웹 문서", "#3b6fd8", "#ffffff", "#1c1c1a"),
}
ROUTES = {"livestage": "listings", "places": "places", "search": "web"}

CSS = """
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;font:16px/1.55 -apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo',sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:5}
header b{letter-spacing:.06em;font-size:15px}header i{width:10px;height:10px;border-radius:50%;background:var(--ac);display:block}
header span{margin-left:auto;font-size:12px;opacity:.55}
main{padding:20px 18px 48px;max-width:560px;margin:0 auto}
h1{font-size:23px;line-height:1.3;margin:6px 0 10px;text-wrap:balance;letter-spacing:-.01em}
.tag{display:inline-block;font-size:12px;padding:3px 9px;border-radius:99px;background:var(--ac);color:#fff;font-weight:600}
.meta{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:16px 0;padding:14px 16px;border:1px solid var(--line);border-radius:14px;font-size:15px}
.meta dt{opacity:.55}.meta dd{margin:0;font-variant-numeric:tabular-nums}
p{margin:12px 0;opacity:.88}
.hero{height:150px;border-radius:18px;margin-bottom:16px;background:linear-gradient(135deg,var(--ac),#6a3df0 60%,#111);display:flex;align-items:flex-end;padding:14px;color:#fff;font-weight:700;font-size:13px;letter-spacing:.08em}
.rows{border:1px solid var(--line);border-radius:14px;overflow:hidden;margin:14px 0}
.row{display:flex;align-items:center;gap:12px;padding:14px 16px;border-bottom:1px solid var(--line);transition:background .25s,box-shadow .25s}
.row:last-child{border-bottom:0}.row b{flex:1}.row small{opacity:.55;font-size:12px;display:block;font-weight:400}
.row .p{font-variant-numeric:tabular-nums;font-weight:600}
.row.on{background:color-mix(in srgb,var(--ac) 16%,transparent);box-shadow:inset 3px 0 0 var(--ac)}
.btn{display:block;width:100%;padding:15px;border:0;border-radius:14px;background:var(--ac);color:#fff;font:600 16px/1 inherit;text-align:center;text-decoration:none;margin-top:16px}
.btn.off{opacity:.35}.btn.wait{animation:pulse 1.4s ease-in-out infinite}
@keyframes pulse{50%{opacity:.55}}
.qty{display:flex;align-items:center;gap:14px;justify-content:space-between;padding:14px 16px;border:1px solid var(--line);border-radius:14px}
.qty div{display:flex;align-items:center;gap:14px}.qty button{width:34px;height:34px;border-radius:50%;border:1px solid var(--line);background:none;color:inherit;font-size:18px}
.qty output{min-width:20px;text-align:center;font-weight:700;font-variant-numeric:tabular-nums}
.sum{display:flex;justify-content:space-between;align-items:baseline;margin-top:18px;font-size:15px}.sum b{font-size:22px;font-variant-numeric:tabular-nums}
.steps{display:flex;gap:6px;margin:4px 0 18px}.steps span{flex:1;height:4px;border-radius:4px;background:var(--line);transition:background .4s}.steps span.on{background:var(--ac)}
.note{font-size:13px;padding:11px 14px;border-radius:12px;background:color-mix(in srgb,var(--ac) 14%,transparent);margin-top:14px}
.done{text-align:center;padding:26px 0}.done .ok{width:64px;height:64px;border-radius:50%;background:var(--ac);margin:0 auto 14px;display:grid;place-items:center;color:#fff;font-size:30px}
.done code{font:600 17px ui-monospace,monospace;letter-spacing:.04em}
#cur{position:fixed;left:0;top:0;width:26px;height:26px;margin:-4px 0 0 -4px;pointer-events:none;z-index:9;transition:transform .7s cubic-bezier(.3,.7,.2,1);transform:translate(70vw,80vh);filter:drop-shadow(0 2px 4px rgba(0,0,0,.45))}
#cur.tap::after{content:"";position:absolute;left:-8px;top:-8px;width:34px;height:34px;border-radius:50%;border:2px solid var(--ac);animation:tap .45s ease-out}
@keyframes tap{from{transform:scale(.3);opacity:1}to{transform:scale(1.3);opacity:0}}
#who{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);font-size:12px;padding:7px 13px;border-radius:99px;background:#111c;color:#fff;backdrop-filter:blur(8px);white-space:nowrap;z-index:8}
@media (prefers-reduced-motion:reduce){#cur{transition:none}.btn.wait{animation:none}}
"""


def _page(collection: str, title: str, desc: str, body: str, script: str = "") -> bytes:
    site, ac, bg, fg = SITES[collection]
    e = html.escape
    line = "#ffffff22" if bg.startswith("#0") else "#00000014"
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · {site}</title>
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:site_name" content="{site}"><meta property="og:type" content="website">
<style>:root{{--ac:{ac};--bg:{bg};--fg:{fg};--line:{line}}}{CSS}</style></head>
<body><header><i></i><b>{site}</b><span>가상 사이트</span></header><main>{body}</main>{script}</body></html>""".encode()


def _meta(pairs: list[tuple[str, str]]) -> str:
    return "<dl class=meta>" + "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(str(v))}</dd>" for k, v in pairs if v) + "</dl>"


def _find(world: dict, collection: str, item_id: str) -> dict | None:
    return next((x for x in world.get(collection, []) if x["id"] == item_id and x.get("published", True)), None)


def _listing(e: dict, tz: str) -> bytes:
    rows = "".join(f"<div class=row><b>{html.escape(k)}<small>남은 수량 {e.get('stock', {}).get(k, 0)}</small></b><span class=p>{won(v)}</span></div>"
                   for k, v in e.get("prices", {}).items())
    body = (f"<div class=hero>{html.escape(e.get('venue', ''))}</div>"
            + ("<span class=tag>공식 공고</span>" if e.get("official") else "")
            + f"<h1>{html.escape(e['title'])}</h1>"
            + _meta([("일시", kdate(e.get("date"), tz)), ("장소", e.get("venue", "")), ("공고일", kdate(e.get("published_at"), tz))])
            + f"<p>{html.escape(e.get('body', ''))}</p><div class=rows>{rows}</div>"
            + f"<a class=btn href='/web/livestage/{e['id']}/booking'>예매하기</a>")
    return _page("listings", e["title"], e.get("body", "")[:110], body)


def _place(e: dict) -> bytes:
    body = (f"<span class=tag>{html.escape(e.get('category', '장소'))}</span><h1>{html.escape(e['title'])}</h1>"
            + _meta([("가격", (("1인 " if e.get("category") == "식당" else "") + won(e["price"])) if e.get("price") else ""),
                     ("위치", e.get("area", "")), ("거리", e.get("near", "")), ("영업", e.get("hours", ""))])
            + f"<p>{html.escape(e.get('body', ''))}</p>")
    return _page("places", e["title"], e.get("body", "")[:110], body)


def _doc(e: dict, tz: str) -> bytes:
    body = (("<span class=tag>공식</span>" if e.get("official") else "") + f"<h1>{html.escape(e['title'])}</h1>"
            + _meta([("게시일", kdate(e.get("published_at"), tz))]) + f"<p>{html.escape(e.get('body', ''))}</p>")
    return _page("web", e["title"], e.get("body", "")[:110], body)


BOOKING_JS = """
<svg id=cur viewBox="0 0 24 24"><path d="M4 2l15 9-6.5 1.6L9 19z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>
<div id=who hidden>가상 예약 처리 결과를 화면에 재현하고 있습니다</div>
<script>
const ID=%s, $=s=>document.querySelector(s), won=n=>n.toLocaleString('ko-KR')+'원', sleep=ms=>new Promise(r=>setTimeout(r,ms));
let shown=0, busy=false, L=null;
async function tap(el){ if(!el) return; el.scrollIntoView({block:'center',behavior:'smooth'}); await sleep(250);
  const r=el.getBoundingClientRect(), c=$('#cur'); c.style.transform=`translate(${r.left+r.width*.62}px,${r.top+r.height*.55}px)`;
  await sleep(760); c.classList.remove('tap'); void c.offsetWidth; c.classList.add('tap'); await sleep(260); }
function steps(n){ document.querySelectorAll('.steps span').forEach((s,i)=>s.classList.toggle('on',i<n)); }
function pick(){ steps(1); $('#view').innerHTML='<div class=rows>'+Object.entries(L.prices).map(([k,v])=>
  `<div class=row data-o="${k}"><b>${k}<small>남은 수량 ${L.stock[k]??0}</small></b><span class=p>${won(v)}</span></div>`).join('')+
  '</div><div class=qty><span>수량</span><div><button>−</button><output id=q>1</output><button id=plus>+</button></div></div>'+
  '<div class=sum><span>합계</span><b id=total>—</b></div><button class="btn off" id=next>다음</button>'; }
async function hold(h){ if(!$('.row[data-o]')) pick();
  const row=[...document.querySelectorAll('.row[data-o]')].find(r=>r.dataset.o===h.option);
  await tap(row); document.querySelectorAll('.row').forEach(r=>r.classList.remove('on')); row&&row.classList.add('on'); $('#total').textContent=won(h.unit_price);
  for(let i=1;i<h.quantity;i++){ await tap($('#plus')); $('#q').textContent=i+1; $('#total').textContent=won(h.unit_price*(i+1)); }
  await sleep(300); $('#next').classList.remove('off'); await tap($('#next')); steps(2);
  $('#view').innerHTML=`<dl class=meta><dt>공연</dt><dd>${L.title}</dd><dt>일시</dt><dd>${L.when}</dd><dt>좌석</dt><dd>${h.option} ${h.quantity}매</dd></dl>`+
   `<div class=sum><span>결제 금액</span><b>${won(h.total)}</b></div><button class="btn wait" id=pay>결제하기</button>`+
   '<div class=note>좌석을 잡아 두었습니다. 결제는 사용자의 승인을 받은 뒤에만 진행합니다.</div>'; }
async function done(b){ if($('#pay')){ $('#pay').classList.remove('wait'); await tap($('#pay')); } steps(3);
  $('#view').innerHTML=`<div class=done><div class=ok>✓</div><h1>예매가 완료됐습니다</h1><p>${b.title}<br>${L.when} · ${b.option} ${b.quantity}매 · ${won(b.total)}</p><p>예매 번호<br><code>${b.booking_id}</code></p></div>`;
  $('#cur').style.opacity=0; }
async function poll(){ if(busy) return; busy=true;
  try{ const s=await (await fetch('/web/api/booking/'+ID,{cache:'no-store'})).json(); L=s.listing;
    if(!shown){ pick(); shown=1; }
    if(s.hold||s.booking) $('#who').hidden=false;
    if(s.hold&&shown<2){ await hold(s.hold); shown=2; }
    if(s.booking&&shown<3){ if(shown<2&&s.hold){ await hold(s.hold); } await done(s.booking); shown=3; $('#who').hidden=true; }
  }catch(e){} busy=false; }
poll(); setInterval(poll,900);
</script>"""


def _booking(e: dict) -> bytes:
    body = (f"<h1>{html.escape(e['title'])}</h1><div class=steps><span></span><span></span><span></span></div><div id=view></div>")
    return _page("listings", "예매 · " + e["title"], "좌석 선택과 결제", body, BOOKING_JS % json.dumps(e["id"]))


def booking_state(world: dict, listing_id: str, tz: str) -> dict:
    e = _find(world, "listings", listing_id) or {}
    hold = next((h for h in reversed(world.get("holds", [])) if h["listing_id"] == listing_id), None)
    booking = next((b for b in reversed(world.get("bookings", [])) if b["listing_id"] == listing_id), None)
    return {"listing": {"title": e.get("title", ""), "when": kdate(e.get("date"), tz), "venue": e.get("venue", ""),
                        "prices": e.get("prices", {}), "stock": e.get("stock", {})},
            "hold": hold, "booking": booking}


def render(path: str, world: dict, tz: str, assets: Path) -> tuple[int, bytes, str]:
    """/web/... 경로 하나를 낸다. (상태, 본문, 형식)"""
    parts = [p for p in path.split("?")[0].split("/") if p][1:]
    HTML = "text/html; charset=utf-8"
    if len(parts) == 3 and parts[:2] == ["api", "booking"]:
        return 200, json.dumps(booking_state(world, parts[2], tz), ensure_ascii=False).encode(), "application/json; charset=utf-8"
    if len(parts) == 2 and parts[0] == "story":      # 스토리 사진. 폴더 밖으로 나가는 경로는 받지 않는다
        f = (assets / parts[1]).resolve()
        if f.parent == assets.resolve() and f.is_file():
            ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".webp": "image/webp"}
            return 200, f.read_bytes(), ctype.get(f.suffix.lower(), "application/octet-stream")
        return 404, b"not found", "text/plain"
    if len(parts) >= 2 and parts[0] in ROUTES:
        collection = ROUTES[parts[0]]
        e = _find(world, collection, parts[1])
        if e is None:
            return 404, _page(collection, "찾을 수 없는 페이지", "", "<h1>찾을 수 없는 페이지입니다</h1>"), HTML
        if collection == "listings":
            return 200, (_booking(e) if parts[2:] == ["booking"] else _listing(e, tz)), HTML
        return 200, (_place(e) if collection == "places" else _doc(e, tz)), HTML
    return 404, b"not found", "text/plain"
