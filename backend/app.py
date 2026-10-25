from flask import Flask,request,jsonify,render_template
import sqlite3
from pathlib import Path
from datetime import datetime,timedelta
from risk_engine import calculate_risk

BASE=Path(__file__).resolve().parent
DB=BASE.parent/"database"/"atm.db"
app=Flask(__name__,template_folder="templates",static_folder="static")

def conn():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init_db():
    DB.parent.mkdir(exist_ok=True)
    c=conn()
    c.execute("CREATE TABLE IF NOT EXISTS accounts(card_no TEXT PRIMARY KEY,pin TEXT,balance REAL,daily_limit REAL,failed INTEGER DEFAULT 0,locked_until TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY AUTOINCREMENT,card_no TEXT,amount REAL,risk_score INTEGER,risk_level TEXT,state TEXT,status TEXT,reason TEXT,created_at TEXT)")
    if not c.execute("SELECT 1 FROM accounts WHERE card_no='1234567890'").fetchone():
        c.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?)",("1234567890","2007",500000,20000,0,None))
    c.commit(); c.close()

@app.get("/")
def index(): return render_template("index.html")

@app.post("/api/withdraw")
def withdraw():
    d=request.get_json() or {}; card=str(d.get("card_no","")); pin=str(d.get("pin",""))
    try: amount=float(d.get("amount",0))
    except: amount=0
    if amount<=0 or amount%100: return jsonify(ok=False,message="Amount must be a positive multiple of Rs.100."),400
    c=conn(); a=c.execute("SELECT * FROM accounts WHERE card_no=?",(card,)).fetchone()
    if not a: c.close(); return jsonify(ok=False,message="Invalid card number."),401
    now=datetime.utcnow()
    if a["locked_until"] and datetime.fromisoformat(a["locked_until"])>now:
        c.close(); return jsonify(ok=False,message="Account temporarily locked."),403
    if pin!=a["pin"]:
        n=a["failed"]+1; lock=(now+timedelta(minutes=2)).isoformat() if n>=3 else None
        c.execute("UPDATE accounts SET failed=?,locked_until=? WHERE card_no=?",(n,lock,card)); c.commit(); c.close()
        return jsonify(ok=False,message=f"Invalid PIN. Attempt {n}/3."),401
    c.execute("UPDATE accounts SET failed=0 WHERE card_no=?",(card,))
    since=(now-timedelta(minutes=10)).isoformat()
    recent=c.execute("SELECT COUNT(*) n FROM transactions WHERE card_no=? AND created_at>=? AND status='SUCCESS'",(card,since)).fetchone()["n"]
    score,level,reasons=calculate_risk(amount,recent,0,a["balance"])
    limit=20000 if level=="LOW" else (10000 if level=="MEDIUM" else 0)
    if amount>a["balance"]: status="FAILED"; state="FAILED"; msg="Insufficient account balance."; reasons.append("Insufficient balance")
    elif amount>limit: status="ADDITIONAL_VERIFICATION"; state="VERIFICATION_REQUIRED"; msg=f"Additional verification required. Current limit: Rs.{limit:,.0f}"
    elif level=="HIGH": status="BLOCKED"; state="FAILED"; msg="High-risk transaction blocked."
    else:
        state="INITIATED"; state="AUTHENTICATED"; state="AUTHORIZED"; state="DISPENSING"
        dispensing=True
        if dispensing:
            c.execute("UPDATE accounts SET balance=balance-? WHERE card_no=?",(amount,card))
            state="COMPLETED"; status="SUCCESS"; msg="Cash dispensed and transaction completed."
        else:
            state="ROLLED_BACK"; status="FAILED"; msg="Dispensing failed; transaction rolled back."
    c.execute("INSERT INTO transactions(card_no,amount,risk_score,risk_level,state,status,reason,created_at) VALUES(?,?,?,?,?,?,?,?)",
              (card,amount,score,level,state,status,"; ".join(reasons),now.isoformat()))
    c.commit(); bal=c.execute("SELECT balance FROM accounts WHERE card_no=?",(card,)).fetchone()["balance"]; c.close()
    return jsonify(ok=True,message=msg,risk_score=score,risk_level=level,state=state,status=status,allowed_limit=limit,reasons=reasons,balance=bal)

@app.get("/api/account/<card>")
def account(card):
    c=conn(); r=c.execute("SELECT card_no,balance,daily_limit FROM accounts WHERE card_no=?",(card,)).fetchone(); c.close()
    return (jsonify(ok=True,**dict(r)) if r else (jsonify(ok=False),404))

@app.get("/api/transactions/<card>")
def history(card):
    c=conn(); rows=c.execute("SELECT id,amount,risk_score,risk_level,state,status,created_at FROM transactions WHERE card_no=? ORDER BY id DESC LIMIT 20",(card,)).fetchall(); c.close()
    return jsonify(ok=True,transactions=[dict(x) for x in rows])

if __name__=="__main__":
    init_db(); app.run(debug=True)
