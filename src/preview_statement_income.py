import argparse
import contextlib
import json
import sqlite3
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


def cash_entries(row):
    kind=row['type']
    amount=row['amount']
    fee=row.get('commission',0)
    if type(amount) is not int or amount<0 or type(fee) is not int or fee<0:
        raise ValueError('Importe o comision invalida')
    if kind=='INTERNAL_TRANSFER':
        source,target=row['from_bucket'],row['to_bucket']
        if source==target or {source,target}!={'BROKER_CASH','BANK_SWEEP'} or fee:
            raise ValueError('Transferencia interna invalida')
        return [(source,-amount),(target,amount)]
    if kind == 'INTEREST':
        bucket = row.get('cash_bucket', 'BROKER_CASH')
        if bucket not in ('BROKER_CASH', 'BANK_SWEEP'):
            raise ValueError('Compartimento de intereses invalido')
        return [(bucket, amount - fee)]
    if kind in ('SELL','CASH_IN','DIVIDEND'):
        return [('BROKER_CASH',amount-fee)]
    if kind in ('BUY','CASH_OUT','WITHHOLDING','FEE'):
        return [('BROKER_CASH',-amount-fee)]
    raise ValueError('Tipo de movimiento no soportado')


def reconcile(data,opening_cash,opening_quantities):
    balances=dict(opening_cash)
    qty=dict(opening_quantities)
    fees=0
    for r in data['movements']:
        date.fromisoformat(r['date'])
        if not data['period_start']<=r['date']<=data['period_end']:
            raise ValueError('Fecha fuera del periodo')
        if r['type'] in ('BUY','SELL'):
            if type(r['qty']) is not int or r['qty']<=0:
                raise ValueError('Cantidad invalida')
            price=Decimal(r['price'])
            if not price.is_finite() or price<=0:
                raise ValueError('Precio invalido')
            qty[r['ticker']]=qty.get(r['ticker'],0)+(r['qty'] if r['type']=='BUY' else -r['qty'])
        for bucket,amount in cash_entries(r):
            balances[bucket]=balances.get(bucket,0)+amount
        fees+=r.get('commission',0)
    qty={k:v for k,v in qty.items() if v}
    if any(v<0 for v in qty.values()):
        raise ValueError('Cantidad final negativa')
    if sum(balances.values())!=data['closing_cash_minor'] or qty!=data['closing_quantities'] or fees!=data['commission_minor']:
        raise ValueError('No coinciden efectivo total, cantidades o comisiones')
    if balances.get('BANK_SWEEP',0)!=data['reported_sweep_closing_minor']:
        raise ValueError('El barrido bancario no coincide')
    return balances,qty,fees


def preview_database(conn,data,alias):
    a=conn.execute('SELECT account_id FROM accounts WHERE alias=?',(alias,)).fetchone()
    if not a:
        raise ValueError('Cuenta no encontrada')
    aid=a[0]
    previous=conn.execute('SELECT period_end,closing_cash_minor FROM statements WHERE account_id=? ORDER BY period_end DESC LIMIT 1',(aid,)).fetchone()
    expected=(date.fromisoformat(data['period_start'])-timedelta(days=1)).isoformat()
    if not previous or previous!=(expected,data['opening_cash_minor']):
        raise ValueError('El cierre anterior no enlaza con este mes')
    if conn.execute('SELECT 1 FROM movements WHERE account_id=? AND trade_date>=? LIMIT 1',(aid,data['period_start'])).fetchone():
        raise ValueError('Hay movimientos de este periodo o posteriores')
    balances=dict(conn.execute("""SELECT c.cash_bucket,SUM(c.amount_minor) FROM cash_entries c
        JOIN movements m ON m.movement_id=c.movement_id WHERE m.account_id=?
        AND m.status='active' AND m.classification_status='confirmed' AND c.currency='USD'
        AND c.cash_bucket IN ('BROKER_CASH','BANK_SWEEP') GROUP BY c.cash_bucket""",(aid,)))
    qty=dict(conn.execute("SELECT ticker,quantity_nanos FROM portfolio_quantities WHERE account_id=? AND currency='USD' AND quantity_nanos!=0",(aid,)))
    if sum(balances.values())!=data['opening_cash_minor'] or qty!=data['opening_quantities']:
        raise ValueError('Historial vigente distinto al saldo inicial')
    return reconcile(data,balances,qty)


def main():
    from src.pipeline import DB_PATH
    parser=argparse.ArgumentParser(description='Vista previa USD con ingresos y barridos; NO importa')
    parser.add_argument('--data',required=True,type=Path)
    parser.add_argument('--account',default='Principal')
    a=parser.parse_args()
    data=json.loads(a.data.read_text(encoding='utf-8'))
    db=Path(DB_PATH).resolve()
    with contextlib.closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
        balances,qty,fees=preview_database(conn,data,a.account)
    print('Continuidad con marzo: OK')
    print('Movimientos:',len(data['movements']))
    print('Efectivo total USD:',Decimal(sum(balances.values()))/100)
    print('BROKER_CASH USD:',Decimal(balances.get('BROKER_CASH',0))/100)
    print('BANK_SWEEP USD:',Decimal(balances.get('BANK_SWEEP',0))/100)
    for ticker,quantity in qty.items():
        print('Posicion final:',ticker,Decimal(quantity)/1000000000)
    print('Comisiones USD:',Decimal(fees)/100)
    print('VISTA PREVIA: sin escrituras. No calcula ganancia realizada ni costo promedio.')

if __name__=='__main__':
    main()
