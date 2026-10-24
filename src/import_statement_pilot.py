from pathlib import Path
import argparse
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
import contextlib

def validate(data):
    rows = data["movements"]
    if any(r["type"] not in ("BUY", "CASH_IN") for r in rows):
        raise ValueError("Piloto limitado a compras y entradas de efectivo")
    cash = data["opening_cash_minor"] + sum(
        r["amount"] if r["type"] == "CASH_IN" else -r["amount"]-r["commission"]
        for r in rows)
    qty = sum(r["qty"] for r in rows if r["type"] == "BUY")
    costs = sum(r["amount"] for r in rows if r["type"] == "BUY")
    fees = sum(r["commission"] for r in rows)
    if (cash,qty,costs,fees) != (data["closing_cash_minor"],data["quantity_nanos"],
                               data["cost_basis_minor"],data["commission_minor"]):
        raise ValueError("La extraccion no concilia con los controles de febrero")
    return cash,qty,costs,fees


def apply_import(data, pdf, account):
    from src.pipeline import connect, DB_PATH
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    conn = connect()
    try:
        if conn.execute("SELECT 1 FROM statements WHERE file_sha256=?", (digest,)).fetchone():
            raise ValueError("Este PDF ya fue importado; no se modifico nada")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = Path(DB_PATH).with_name(f"trading-before-feb-import-{stamp}.db")
        with contextlib.closing(sqlite3.connect(backup)) as target:
            conn.backup(target)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR IGNORE INTO accounts(alias,base_currency) VALUES (?, 'USD')", (account,))
        account_id = conn.execute("SELECT account_id FROM accounts WHERE alias=?", (account,)).fetchone()[0]
        if conn.execute("SELECT 1 FROM statements WHERE account_id=? AND period_start=? AND period_end=?",
                        (account_id,data["period_start"],data["period_end"])).fetchone():
            raise ValueError("Ya existe un estado para esta cuenta y periodo; revisar antes de duplicar")
        if conn.execute("SELECT 1 FROM movements WHERE account_id=? LIMIT 1", (account_id,)).fetchone():
            raise ValueError("El piloto requiere una cuenta sin movimientos previos")
        conn.execute("""INSERT OR IGNORE INTO instruments(ticker,created_at,updated_at)
            VALUES ('CRM',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
        sid = conn.execute("""INSERT INTO statements(account_id,period_start,period_end,
            file_name,file_sha256,opening_cash_minor,closing_cash_minor,reported_long_value_minor,
            reported_total_value_minor,reported_costs_fees_minor,currency,import_status,reconciliation_status)
            VALUES (?,?,?,?,?,?,?,?,?,?,'USD','imported','quantity_cash_checked')""",
            (account_id,data['period_start'],data['period_end'],pdf.name,digest,
             data['opening_cash_minor'],data['closing_cash_minor'],data['market_value_minor'],
             data['market_value_minor']+data['closing_cash_minor'],data['commission_minor'])).lastrowid
        for seq,r in enumerate(data['movements'],1):
            section = 'Transaction' if r['type']=='BUY' else 'Deposit & Withdrawals'
            rid = conn.execute("""INSERT INTO statement_rows(statement_id,page_number,section,
                row_number,raw_text,raw_entry_type,raw_symbol,raw_quantity,raw_price,raw_amount,
                raw_commission,review_status) VALUES (?,?,?,?,?,?,?,?,?,?,?,'reviewed')""",
                (sid,r['page'],section,r['row'],json.dumps(r,ensure_ascii=False),
                 'Trade Entry' if r['type']=='BUY' else 'Journal Entry(Cash)',r['ticker'],
                 str(r['qty']) if r['qty'] is not None else None,r['price'],
                 str(r['amount']),str(r['commission']))).lastrowid
            mid = conn.execute("""INSERT INTO movements(account_id,source_row_id,movement_type,ticker,
                trade_date,source_sequence,quantity_nanos,unit_price_decimal,gross_amount_minor,
                commission_minor,currency,classification_status,notes)
                VALUES (?,?,?,?,?,?,?,?,?,?,'USD','confirmed',?)""",
                (account_id,rid,r['type'],r['ticker'],r['date'],seq,r['qty'],r['price'],
                 r['amount'],r['commission'],
                 'Entrada de efectivo segun estado; origen economico no determinado'
                 if r['type']=='CASH_IN' else 'Importe del estado; no recalculado con precio redondeado')).lastrowid
            cash = r['amount'] if r['type']=='CASH_IN' else -r['amount']-r['commission']
            conn.execute("INSERT INTO cash_entries(movement_id,cash_bucket,amount_minor,currency) VALUES (?,'BROKER_CASH',?,'USD')", (mid,cash))
        conn.execute("""INSERT INTO holding_snapshots(statement_id,ticker,quantity_nanos,
            market_price_decimal,market_value_minor,average_cost_decimal,cost_basis_minor,unrealized_pl_minor)
            VALUES (?,'CRM',?,?,?,?,?,?)""", (sid,data['quantity_nanos'],data['market_price'],
            data['market_value_minor'],data['average_cost'],data['cost_basis_minor'],data['unrealized_pl_minor']))
        quantity = conn.execute("SELECT quantity_nanos FROM portfolio_quantities WHERE account_id=? AND ticker='CRM'",(account_id,)).fetchone()[0]
        cash = conn.execute("""SELECT SUM(c.amount_minor) FROM cash_entries c JOIN movements m
            ON m.movement_id=c.movement_id WHERE m.account_id=? AND m.status='active'""",(account_id,)).fetchone()[0]
        if (quantity,cash)!=(data['quantity_nanos'],data['closing_cash_minor']):
            raise ValueError('Validacion posterior fallida')
        conn.commit()
        print('Importacion confirmada: 5 movimientos, 5 efectos de efectivo, 1 posicion reportada.')
        print('Tabla positions sin modificar. Respaldo:',backup.name)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main():
    parser=argparse.ArgumentParser(description='Piloto supervisado de febrero; no extrae PDF automaticamente')
    parser.add_argument('--data',required=True,type=Path)
    parser.add_argument('--pdf',type=Path)
    parser.add_argument('--account',default='Principal')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--confirm-reviewed-pdf',action='store_true')
    args=parser.parse_args()
    data=json.loads(args.data.read_text(encoding='utf-8'))
    cash,qty,cost,fees=validate(data)
    for r in data['movements']:
        print(r['date'],r['type'],r['ticker'] or '-',r['qty'],r['amount'],r['commission'])
    print(f'Cierre efectivo: {cash/100:.2f} USD | CRM: {qty/1000000000:.9f}')
    print(f'Base reportada: {cost/100:.2f} USD | comisiones: {fees/100:.2f} USD')
    if not args.apply:
        print('VISTA PREVIA: no se abrio ni modifico la base de datos.')
        return
    if not args.confirm_reviewed_pdf or args.pdf is None or not args.pdf.is_file():
        parser.error('Para guardar: --pdf existente y --confirm-reviewed-pdf tras cotejar los datos')
    apply_import(data,args.pdf,args.account)

if __name__=='__main__':
    main()
