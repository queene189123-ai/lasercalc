#!/usr/bin/env python3
"""Канал выгодных авиабилетов. Python 3.9+, без сторонних библиотек.

Секреты: TP_TOKEN, TG_TOKEN, TG_CHANNEL; необязательные TP_MARKER, PEXELS_KEY.
Режимы: --check (проверить настройки), --test (показать без публикации),
без параметров - опубликовать не больше одного поста.
"""
import html, json, os, random, sqlite3, statistics, sys, time
import urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone

ORIGINS = {"MOW":"Москва","LED":"Петербург","KZN":"Казань","SVX":"Екатеринбург",
"OVB":"Новосибирск","AER":"Сочи","UFA":"Уфа","KUF":"Самара","KJA":"Красноярск","VVO":"Владивосток"}
DEST = {
"MLE":("Мальдивы","Maldives beach","Белый песок, лагуны и виллы над водой."),
"HKT":("Пхукет","Phuket beach","Пляжи, острова и тайская кухня."),
"DPS":("Бали","Bali","Рисовые террасы, храмы и океан."),
"DXB":("Дубай","Dubai skyline","Небоскрёбы, пустыня и тёплое море."),
"CMB":("Шри-Ланка","Sri Lanka","Чайные холмы, слоны и океан."),
"SEZ":("Сейшелы","Seychelles beach","Гранитные скалы и бирюзовая вода."),
"MRU":("Маврикий","Mauritius","Горы, лагуны и коралловые рифы."),
"ZNZ":("Занзибар","Zanzibar beach","Океанские отливы и старый Стоун-Таун."),
"SYX":("Хайнань","Sanya Hainan","Тропический остров на юге Китая."),
"CXR":("Нячанг","Nha Trang","Длинный пляж и вьетнамская кухня."),
"HAV":("Куба","Havana Cuba","Старая Гавана и Карибское море."),
"IST":("Стамбул","Istanbul","Босфор, мечети и базары."),
"TYO":("Токио","Tokyo city","Неон, храмы и отличная еда.")}
DISCOUNT, MIN_DAYS = 0.25, 7
DAY_LIMIT, GAP_MIN, HOURS = 5, 90, range(9,22)
MSK = timezone(timedelta(hours=3))
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prices.db")

def env(name): return os.environ.get(name,"").strip()

def get_json(url,data=None,headers=None,tries=3):
    body=urllib.parse.urlencode(data).encode() if data else None
    head={"User-Agent":"Mozilla/5.0 flight-bot",**(headers or {})}
    for n in range(tries):
        try:
            req=urllib.request.Request(url,body,head)
            with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if n==tries-1 or (e.code!=429 and e.code<500): raise
        except (urllib.error.URLError,TimeoutError):
            if n==tries-1: raise
        time.sleep(5*(n+1))

def aviasales(method,**params):
    url=f"https://api.travelpayouts.com/aviasales/v3/{method}?"+urllib.parse.urlencode(params)
    res=get_json(url,headers={"X-Access-Token":env("TP_TOKEN")})
    if res.get("success") is False: raise RuntimeError(res.get("error"))
    return res.get("data") or []

def telegram(method,**data):
    return get_json(f"https://api.telegram.org/bot{env('TG_TOKEN')}/{method}",data or None,tries=1)["result"]

def open_db():
    db=sqlite3.connect(DB)
    db.execute("CREATE TABLE IF NOT EXISTS prices(route TEXT,day TEXT,price INT,PRIMARY KEY(route,day))")
    db.execute("CREATE TABLE IF NOT EXISTS log(key TEXT,dest TEXT,price INT,ts INT)")
    return db

def usual_price(db,route,price):
    today=date.today()
    old=[r[0] for r in db.execute("SELECT price FROM prices WHERE route=? AND day<? AND day>=?",(route,str(today),str(today-timedelta(days=30))))]
    db.execute("INSERT INTO prices VALUES(?,?,?) ON CONFLICT(route,day) DO UPDATE SET price=min(price,excluded.price)",(route,str(today),price))
    return statistics.median(old) if len(old)>=MIN_DAYS else None

def collect(db):
    found,ok,errors=[],0,0
    def add(o,d,t,base,usual):
        if d in DEST and t.get("price") and t.get("link") and str(t.get("departure_at",""))[:10]>=str(date.today()):
            found.append({"o":o,"d":d,"t":t,"url":base+t["link"],"usual":usual,
            "off":1-t["price"]/usual if usual else 0,
            "key":f"{o}-{d}" if usual else f"{o}-{d}:{t['departure_at'][:10]}"})
    for o in ORIGINS:
        try:
            for t in aviasales("get_special_offers",origin=o,currency="rub",locale="ru"): add(o,t.get("destination"),t,"https://www.aviasales.ru/search",None)
            ok+=1
        except Exception as e: errors+=1; print(o,"спецпредложения:",e,file=sys.stderr)
        for d in DEST:
            try:
                data=aviasales("prices_for_dates",origin=o,destination=d,currency="rub",one_way="false",sorting="price",limit=1)
                ok+=1
                if data and data[0].get("return_at"):
                    t=data[0]; usual=usual_price(db,f"{o}-{d}",t["price"])
                    if usual and 1-t["price"]/usual>=DISCOUNT: add(o,d,t,"https://www.aviasales.ru",usual)
            except Exception as e: errors+=1; print(o,d,"ошибка:",e,file=sys.stderr)
            time.sleep(0.4)
        db.commit()
    print(f"Успешных запросов: {ok}, ошибок: {errors}, кандидатов: {len(found)}")
    if not ok: sys.exit("Авиасейлс не ответил ни разу. Проверьте TP_TOKEN.")
    return found

def allowed(db,now):
    if now.astimezone(MSK).hour not in HOURS: return False
    start=now.astimezone(MSK).replace(hour=0,minute=0,second=0,microsecond=0)
    count=db.execute("SELECT count(*) FROM log WHERE ts>=?",(int(start.timestamp()),)).fetchone()[0]
    last=db.execute("SELECT max(ts) FROM log").fetchone()[0] or 0
    return count<DAY_LIMIT and now.timestamp()-last>=GAP_MIN*60

def fresh(db,found,now):
    ts,res=now.timestamp(),[]
    for c in found:
        same=db.execute("SELECT min(price) FROM log WHERE key=? AND ts>?",(c["key"],ts-7*86400)).fetchone()[0]
        recent=db.execute("SELECT 1 FROM log WHERE dest=? AND ts>?",(c["d"],ts-86400)).fetchone()
        if not recent and (same is None or c["t"]["price"]<=same*0.93): res.append(c)
    last=dict(db.execute("SELECT dest,max(ts) FROM log GROUP BY dest"))
    return sorted(res,key=lambda c:(-c["off"],last.get(c["d"],0),c["t"]["price"]))

def money(x): return f"{int(x):,}".replace(","," ")+" ₽"
def ru_date(s): return date.fromisoformat(s[:10]).strftime("%d.%m.%Y")
def partner(url):
    if not env("TP_MARKER"): return None
    return url+("&" if "?" in url else "?")+urllib.parse.urlencode({"marker":env("TP_MARKER")})

def make_post(c):
    t,(name,_,about)=c["t"],DEST[c["d"]]; back=t.get("return_at")
    lines=[f"🔥 <b>{ORIGINS[c['o']]} → {name} за {money(t['price'])}</b>","",about,"",
    ("✈️ Туда и обратно" if back else "✈️ В одну сторону"),
    "📅 "+ru_date(t["departure_at"])+(" – "+ru_date(back) if back else "")]
    if "transfers" in t: lines.append(f"🔁 Пересадок за всю поездку: {t['transfers']+t.get('return_transfers',0)}")
    if c["usual"]: lines.append(f"💰 На {round(c['off']*100)}% дешевле обычного (~{money(c['usual'])})")
    lines.append("")
    link=lambda u,label:f'<a href="{html.escape(u)}">{label}</a>'
    if partner(c["url"]):
        lines.append("👉 "+link(partner(c["url"]),"Купить (партнёрская ссылка)")); lines.append(link(c["url"],"Обычная ссылка"))
    else: lines.append("👉 "+link(c["url"],"Смотреть билет"))
    lines += ["","<i>Цена найдена недавно и могла измениться.</i>"]
    return "\n".join(lines)

def photo(query):
    if not env("PEXELS_KEY"): return None
    try:
        url="https://api.pexels.com/v1/search?"+urllib.parse.urlencode({"query":query,"per_page":15,"orientation":"landscape"})
        p=random.choice(get_json(url,headers={"Authorization":env("PEXELS_KEY")})["photos"])
        return p["src"]["large"],p["photographer"]
    except Exception as e: print("Фото не получено:",e,file=sys.stderr)

def publish(c):
    text,pic=make_post(c),photo(DEST[c["d"]][1]); chat=env("TG_CHANNEL")
    if pic:
        try:
            telegram("sendPhoto",chat_id=chat,photo=pic[0],parse_mode="HTML",caption=f"{text}\n📷 {html.escape(pic[1])} / Pexels")
            return
        except urllib.error.HTTPError as e: print("Фото отклонено:",e,file=sys.stderr)
    telegram("sendMessage",chat_id=chat,text=text,parse_mode="HTML")

def check():
    def admin():
        me=telegram("getMe")["id"]
        m=telegram("getChatMember",chat_id=env("TG_CHANNEL"),user_id=me)
        assert m["status"]=="administrator" and m.get("can_post_messages"),"дайте боту право публиковать сообщения"
    tests=[("Токен Travelpayouts",lambda:aviasales("get_special_offers",origin="MOW")),("Бот и права в канале",admin)]
    if env("PEXELS_KEY"): tests.append(("Фото Pexels",lambda:photo("Maldives") or sys.exit("ключ не работает")))
    bad=0
    for name,fn in tests:
        try: fn(); print("✅",name)
        except BaseException as e: bad+=1; print("❌",name,"-",e)
    sys.exit(1 if bad else 0)

def main():
    if "--check" in sys.argv: check()
    test="--test" in sys.argv
    db,now=open_db(),datetime.now(timezone.utc)
    found=fresh(db,collect(db),now)
    if test:
        for c in found[:DAY_LIMIT]: print(make_post(c),"\n")
    elif found and allowed(db,now):
        c=found[0]; publish(c)
        db.execute("INSERT INTO log VALUES(?,?,?,?)",(c["key"],c["d"],c["t"]["price"],int(now.timestamp())))
        db.commit(); print("Опубликовано:",c["o"],c["d"])
    else: print("Сейчас публиковать нечего (нет предложений, ночь или лимит).")

if __name__=="__main__": main()
