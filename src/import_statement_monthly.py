import argparse
import contextlib
import hashlib
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path


def calculate(data, opening_cash, opening_qty):
    cash = opening_cash
    qty = dict(opening_qty)
    fees = 0
    for r in data['movements']:
        if r['type'] not in ('BUY','SELL','CASH_IN','CASH_OUT'):
            raise ValueError('Tipo no soportado por esta version')
        if not data['period_start'] <= r['date'] <= data['period_end']:
            raise ValueError('Fecha fuera del periodo')
        date.fromisoformat(r['date'])
        if any(type(r[k]) is not int or r[k]<0 for k in ('amount','commission')):
            raise ValueError('Importes invalidos')
        if r['type'] in ('BUY','SELL'):
            if type(r['qty']) is not int or r['qty']<=0 or not r['ticker']:
                raise ValueError('Cantidad o ticker invalido')
            price=Decimal(r['price'])
            if not price.is_finite() or price<=0:
                raise ValueError('Precio invalido')
            qty[r['ticker']]=qty.get(r['ticker'],0)+(r['qty'] if r['type']=='BUY' else -r['qty'])
        fees += r['commission']
        cash += cash_effect(r)
    qty={k:v for k,v in qty.items() if v!=0}
    if any(v<0 for v in qty.values()):
        raise ValueError('Posicion final negativa')
    if (cash,qty,fees)!=(data['closing_cash_minor'],data['closing_quantities'],data['commission_minor']):
        raise ValueError(f'No concilia: cash={cash}, quantities={qty}, fees={fees}')
    return cash,qty,fees


def cash_effect(r):
    return (r['amount'] if r['type'] in ('SELL','CASH_IN') else -r['amount'])-r['commission']


def check_previous(conn, data, alias):
    row=conn.execute('SELECT account_id FROM accounts WHERE alias=?',(alias,)).fetchone()
    if not row:
        raise ValueError('Cuenta inexistente; importar primero el mes anterior')
    aid=row[0]
    previous=conn.execute('SELECT period_end,closing_cash_minor FROM statements WHERE account_id=? ORDER BY period_end DESC LIMIT 1',(aid,)).fetchone()
    expected=(date.fromisoformat(data['period_start'])-timedelta(days=1)).isoformat()
    if not previous or previous[0]!=expected or previous[1]!=data['opening_cash_minor']:
        raise ValueError('El ultimo estado no enlaza con el inicio del nuevo mes')
    if conn.execute('SELECT 1 FROM movements WHERE account_id=? AND trade_date>=? LIMIT 1',(aid,data['period_start'])).fetchone():
        raise ValueError('Existen movimientos en este periodo o posteriores')
    cash=conn.execute("""SELECT COALESCE(SUM(c.amount_minor),0) FROM cash_entries c
      JOIN movements m ON m.movement_id=c.movement_id
      WHERE m.account_id=? AND m.status='active' AND m.classification_status='confirmed'
      AND c.cash_bucket='BROKER_CASH' AND c.currency='USD'""",(aid,)).fetchone()[0]
    quantities=dict(conn.execute("SELECT ticker,quantity_nanos FROM portfolio_quantities WHERE account_id=? AND currency='USD' AND quantity_nanos!=0",(aid,)).fetchall())
    if cash!=data['opening_cash_minor'] or quantities!=data['opening_quantities']:
        raise ValueError('El historial vigente no coincide con los saldos iniciales')
    calculate(data,cash,quantities)
    return aid


def save(conn,data,aid,pdf,digest):
    sid=conn.execute("""INSERT INTO statements(account_id,period_start,period_end,file_name,file_sha256,
      opening_cash_minor,closing_cash_minor,reported_long_value_minor,reported_total_value_minor,
      reported_realized_pl_minor,reported_costs_fees_minor,currency,import_status,reconciliation_status)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,'USD','imported','quantity_cash_checked')""",
      (aid,data['period_start'],data['period_end'],pdf.name,digest,data['opening_cash_minor'],data['closing_cash_minor'],
       sum(h['market_value_minor'] for h in data['holdings']),sum(h['market_value_minor'] for h in data['holdings'])+data['closing_cash_minor'],data.get('reported_realized_pl_minor'),data['commission_minor'])).lastrowid
    for seq,r in enumerate(data['movements'],1):
        if r['ticker']:
            conn.execute("INSERT OR IGNORE INTO instruments(ticker,created_at,updated_at) VALUES (?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",(r['ticker'],))
        rid=conn.execute("""INSERT INTO statement_rows(statement_id,page_number,section,row_number,raw_text,raw_entry_type,review_status)
          VALUES (?,?,?,?,?,?,'reviewed')""",(sid,r['page'],'Transaction' if r['type'] in ('BUY','SELL') else 'Deposit & Withdrawals',r['row'],json.dumps(r),'Trade Entry' if r['type'] in ('BUY','SELL') else 'Journal Entry(Cash)')).lastrowid
        mid=conn.execute("""INSERT INTO movements(account_id,source_row_id,movement_type,ticker,trade_date,source_sequence,
          quantity_nanos,unit_price_decimal,gross_amount_minor,commission_minor,currency,classification_status)
          VALUES (?,?,?,?,?,?,?,?,?,?,'USD','confirmed')""",(aid,rid,r['type'],r['ticker'],r['date'],seq,r['qty'],r['price'],r['amount'],r['commission'])).lastrowid
        conn.execute("INSERT INTO cash_entries(movement_id,cash_bucket,amount_minor,currency) VALUES (?,'BROKER_CASH',?,'USD')",(mid,cash_effect(r)))
    for h in data['holdings']:
        conn.execute("""INSERT INTO holding_snapshots(statement_id,ticker,quantity_nanos,market_price_decimal,
          market_value_minor,average_cost_decimal,cost_basis_minor,unrealized_pl_minor) VALUES (?,?,?,?,?,?,?,?)""",
          (sid,h['ticker'],h['quantity_nanos'],h['market_price'],h['market_value_minor'],h['average_cost'],h['cost_basis_minor'],h['unrealized_pl_minor']))
    quantities=dict(conn.execute("SELECT ticker,quantity_nanos FROM portfolio_quantities WHERE account_id=? AND currency='USD' AND quantity_nanos!=0",(aid,)))
    cash=conn.execute("""SELECT COALESCE(SUM(c.amount_minor),0) FROM cash_entries c JOIN movements m ON m.movement_id=c.movement_id
      WHERE m.account_id=? AND m.status='active' AND m.classification_status='confirmed' AND c.cash_bucket='BROKER_CASH' AND c.currency='USD'""",(aid,)).fetchone()[0]
    if quantities!=data['closing_quantities'] or cash!=data['closing_cash_minor']:
        raise ValueError('Conciliacion posterior fallida')


def main():
    from src.pipeline import DB_PATH
    p=argparse.ArgumentParser(description='Importacion mensual supervisada USD: BUY/SELL/CASH_IN/CASH_OUT')
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--account',default='Principal')
    p.add_argument('--pdf',type=Path)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--confirm-reviewed-pdf',action='store_true')
    a=p.parse_args()
    data=json.loads(a.data.read_text(encoding='utf-8'))
    calculate(data,data['opening_cash_minor'],data['opening_quantities'])
    db=Path(DB_PATH).resolve()
    if not db.is_file():
        p.error('La base existente no se encontro')
    with contextlib.closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
        aid=check_previous(conn,data,a.account)
    print('Continuidad con mes anterior: OK')
    print('Movimientos:',len(data['movements']))
    print('Efectivo final USD:',str(Decimal(data['closing_cash_minor'])/100))
    for ticker,qty in data['closing_quantities'].items():
        print('Posicion final:',ticker,str(Decimal(qty)/1000000000))
    print('Comisiones USD:',str(Decimal(data['commission_minor'])/100))
    if not a.apply:
        print('VISTA PREVIA. Base abierta solo para lectura; sin cambios.')
        return
    if not a.confirm_reviewed_pdf or not a.pdf or not a.pdf.is_file():
        p.error('Se requiere PDF existente y --confirm-reviewed-pdf')
    digest=hashlib.sha256(a.pdf.read_bytes()).hexdigest()
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.execute('PRAGMA foreign_keys=ON')
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        backup=db.with_name(f'trading-before-monthly-import-{stamp}.db')
        with contextlib.closing(sqlite3.connect(backup)) as target:
            conn.backup(target)
        try:
            conn.execute('BEGIN IMMEDIATE')
            aid=check_previous(conn,data,a.account)
            if conn.execute('SELECT 1 FROM statements WHERE file_sha256=?',(digest,)).fetchone():
                raise ValueError('PDF ya importado')
            save(conn,data,aid,a.pdf,digest)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    print('Importacion mensual confirmada. Respaldo:',backup.name)

if __name__=='__main__':
    main()
