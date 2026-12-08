import json
import sqlite3
from decimal import Decimal

DB_PATH = "data/trading.db"
DRY_RUN = False  # Cambia a False para insertar y conciliar mayo 2026 en data/trading.db
ACCOUNT_ID = 1

DAILY_TRADES = [
    # 06 de mayo de 2026 - CRM
    {
        "trade_date": "2026-05-06", "trade_time_et": "09:47:54 AM (ET)", "settle_date": "2026-05-07",
        "broker_order_id": "2fde8754-987b-4344-ba3a-c7dbcdbd643a", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1"), "execution_price_decimal": "183.070000",
        "gross_minor": 18307, "comm_minor": 64, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 6 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-06", "trade_time_et": "09:47:54 AM (ET)", "settle_date": "2026-05-07",
        "broker_order_id": "2fde8754-987b-4344-ba3a-c7dbcdbd643a", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1.351996504"), "execution_price_decimal": "183.070000",
        "gross_minor": 24751, "comm_minor": 86, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 6 de mayo de 2026.pdf",
    },
    # 13 de mayo de 2026 - CRM
    {
        "trade_date": "2026-05-13", "trade_time_et": "10:30:04 AM (ET)", "settle_date": "2026-05-14",
        "broker_order_id": "dd2af675-ebb1-43f4-906f-fadbf7e67419", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("5"), "execution_price_decimal": "167.999000",
        "gross_minor": 84000, "comm_minor": 294, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 13 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-13", "trade_time_et": "10:30:04 AM (ET)", "settle_date": "2026-05-14",
        "broker_order_id": "dd2af675-ebb1-43f4-906f-fadbf7e67419", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1.515128066"), "execution_price_decimal": "167.999000",
        "gross_minor": 25454, "comm_minor": 89, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 13 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-13", "trade_time_et": "02:10:49 PM (ET)", "settle_date": "2026-05-14",
        "broker_order_id": "83ad125c-17d1-4f7f-85b2-232a63ce8747", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("6"), "execution_price_decimal": "165.692400",
        "gross_minor": 99415, "comm_minor": 347, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 13 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-13", "trade_time_et": "02:10:49 PM (ET)", "settle_date": "2026-05-14",
        "broker_order_id": "83ad125c-17d1-4f7f-85b2-232a63ce8747", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1.242362353"), "execution_price_decimal": "165.692400",
        "gross_minor": 20585, "comm_minor": 72, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 13 de mayo de 2026.pdf",
    },
    # 19 de mayo de 2026 - CRM
    {
        "trade_date": "2026-05-19", "trade_time_et": "09:30:01 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "ebc26038-4126-4b11-b4db-a61a6c3085f0", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("10"), "execution_price_decimal": "185.030000",
        "gross_minor": 185030, "comm_minor": 647, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-19", "trade_time_et": "09:53:02 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "54762c41-5de7-4ca4-8fb0-bd16074c69ee", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("3"), "execution_price_decimal": "186.720000",
        "gross_minor": 56016, "comm_minor": 196, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-19", "trade_time_et": "11:25:07 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "ea455343-ea57-4c00-9f0a-c782e19e8e01", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("3"), "execution_price_decimal": "182.210000",
        "gross_minor": 54663, "comm_minor": 191, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-19", "trade_time_et": "11:32:07 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "8c5fc6e7-eb9b-44fa-a5d8-7759bad2f533", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("3"), "execution_price_decimal": "181.840000",
        "gross_minor": 54552, "comm_minor": 190, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-19", "trade_time_et": "11:36:50 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "71239102-38c9-4db2-af8d-b5e889a050ac", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("3"), "execution_price_decimal": "181.500000",
        "gross_minor": 54450, "comm_minor": 190, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-19", "trade_time_et": "11:45:08 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "7167d8e2-876c-404f-a6f7-1c5e304ed210", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("3"), "execution_price_decimal": "181.465700",
        "gross_minor": 54440, "comm_minor": 190, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-19", "trade_time_et": "11:45:08 AM (ET)", "settle_date": "2026-05-20",
        "broker_order_id": "7167d8e2-876c-404f-a6f7-1c5e304ed210", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1.171791693"), "execution_price_decimal": "181.465700",
        "gross_minor": 21264, "comm_minor": 74, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 19 de mayo de 2026.pdf",
    },
    # 22 de mayo de 2026 - CRM
    {
        "trade_date": "2026-05-22", "trade_time_et": "09:49:01 AM (ET)", "settle_date": "2026-05-26",
        "broker_order_id": "41c23ca8-1570-4c85-9745-d3c8c669b207", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("5"), "execution_price_decimal": "182.260000",
        "gross_minor": 91130, "comm_minor": 318, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 22 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-22", "trade_time_et": "10:18:45 AM (ET)", "settle_date": "2026-05-26",
        "broker_order_id": "ace3ae3e-5f5c-4543-bf2a-8155cb39663e", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("4"), "execution_price_decimal": "179.206700",
        "gross_minor": 71683, "comm_minor": 250, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 22 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-22", "trade_time_et": "10:18:45 AM (ET)", "settle_date": "2026-05-26",
        "broker_order_id": "ace3ae3e-5f5c-4543-bf2a-8155cb39663e", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1.049793339"), "execution_price_decimal": "179.206700",
        "gross_minor": 18813, "comm_minor": 65, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 22 de mayo de 2026.pdf",
    },
    # 27 de mayo de 2026 - CRM
    {
        "trade_date": "2026-05-27", "trade_time_et": "09:48:03 AM (ET)", "settle_date": "2026-05-28",
        "broker_order_id": "4b35dcd4-6066-4a26-8db8-b208dfa6d989", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("10"), "execution_price_decimal": "183.500000",
        "gross_minor": 183500, "comm_minor": 642, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 27 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-27", "trade_time_et": "12:03:00 PM (ET)", "settle_date": "2026-05-28",
        "broker_order_id": "26f3410d-39bd-4c67-9d2b-4ad869808030", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("9"), "execution_price_decimal": "180.215000",
        "gross_minor": 162194, "comm_minor": 567, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 27 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-27", "trade_time_et": "12:03:00 PM (ET)", "settle_date": "2026-05-28",
        "broker_order_id": "26f3410d-39bd-4c67-9d2b-4ad869808030", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1.111339233"), "execution_price_decimal": "180.215000",
        "gross_minor": 20028, "comm_minor": 70, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 27 de mayo de 2026.pdf",
    },
    # 29 de mayo de 2026 - CRM, ACN, CORT, ETHA, MA, SGOV
    {
        "trade_date": "2026-05-29", "trade_time_et": "09:57:50 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "3661605d-adbb-4106-90a9-369abec14e46", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("19"), "execution_price_decimal": "184.851800",
        "gross_minor": 351218, "comm_minor": 1229, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "09:57:50 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "3661605d-adbb-4106-90a9-369abec14e46", "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("0.174854333"), "execution_price_decimal": "184.851800",
        "gross_minor": 3232, "comm_minor": 11, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "10:04:54 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "8a28801d-b572-48f7-8249-e7281abfe054", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "CRM",
        "cusip": "79466L302", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("5"), "execution_price_decimal": "187.500000",
        "gross_minor": 93750, "comm_minor": 328, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "01:36:07 PM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "8870e25d-9077-475a-8f20-6399bcee6fb6", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "SELL", "ticker": "ACN",
        "cusip": "G1151C101", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1"), "execution_price_decimal": "186.830000",
        "gross_minor": 18683, "comm_minor": 65, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "11:41:32 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "b1fe9acb-dc11-4aa7-a595-fdd05814f8e3", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "ACN",
        "cusip": "G1151C101", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1"), "execution_price_decimal": "182.850000",
        "gross_minor": 18285, "comm_minor": 63, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "11:42:42 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "ec7711b0-039c-4db5-bbbe-3cb413c3acde", "execution_capacity": "agency",
        "executing_venue": "The NASDAQ Stock Market LLC", "movement_type": "BUY", "ticker": "CORT",
        "cusip": "218352102", "exchange_name": "The NASDAQ Stock Market LLC", "asset_type": "Equity",
        "qty_dec": Decimal("1"), "execution_price_decimal": "68.910000",
        "gross_minor": 6891, "comm_minor": 24, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "01:33:38 PM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "5b8b27ba-2162-443b-b8e7-e0b3ff8d2dc4", "execution_capacity": "agency",
        "executing_venue": "The NASDAQ Stock Market LLC", "movement_type": "BUY", "ticker": "ETHA",
        "cusip": "46438R105", "exchange_name": "The NASDAQ Stock Market LLC", "asset_type": "Equity",
        "qty_dec": Decimal("100"), "execution_price_decimal": "15.389800",
        "gross_minor": 153898, "comm_minor": 538, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "11:38:41 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "12128b36-8214-44a8-8304-3fad50501338", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "MA",
        "cusip": "57636Q104", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1"), "execution_price_decimal": "500.000000",
        "gross_minor": 50000, "comm_minor": 175, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
    {
        "trade_date": "2026-05-29", "trade_time_et": "11:37:37 AM (ET)", "settle_date": "2026-06-01",
        "broker_order_id": "4e2da047-9d11-447f-b6b5-1fafd66c0934", "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange", "movement_type": "BUY", "ticker": "SGOV",
        "cusip": "46436E718", "exchange_name": "New York Stock Exchange", "asset_type": "Equity",
        "qty_dec": Decimal("1"), "execution_price_decimal": "100.680000",
        "gross_minor": 10068, "comm_minor": 35, "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 29 de mayo de 2026.pdf",
    },
]

MONTHLY_ITEMS = [
    # 05/06 CRM
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-06", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1"), "statement_price_decimal": "183.07", "gross_minor": 18307, "comm_minor": 64, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-06", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.351996504"), "statement_price_decimal": "183.07", "gross_minor": 24751, "comm_minor": 86, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # 05/13 CRM
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-13", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("5"), "statement_price_decimal": "168.00", "gross_minor": 84000, "comm_minor": 294, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-13", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.515128066"), "statement_price_decimal": "168.00", "gross_minor": 25454, "comm_minor": 89, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-13", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("6"), "statement_price_decimal": "165.69", "gross_minor": 99415, "comm_minor": 347, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-13", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.242362353"), "statement_price_decimal": "165.69", "gross_minor": 20585, "comm_minor": 72, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # 05/19 CRM
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("10"), "statement_price_decimal": "185.03", "gross_minor": 185030, "comm_minor": 647, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("3"), "statement_price_decimal": "186.72", "gross_minor": 56016, "comm_minor": 196, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("3"), "statement_price_decimal": "182.21", "gross_minor": 54663, "comm_minor": 191, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("3"), "statement_price_decimal": "181.84", "gross_minor": 54552, "comm_minor": 190, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("3"), "statement_price_decimal": "181.50", "gross_minor": 54450, "comm_minor": 190, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("3"), "statement_price_decimal": "181.47", "gross_minor": 54440, "comm_minor": 190, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.171791693"), "statement_price_decimal": "181.47", "gross_minor": 21264, "comm_minor": 74, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # 05/22 CRM
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-22", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("5"), "statement_price_decimal": "182.26", "gross_minor": 91130, "comm_minor": 318, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-22", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("4"), "statement_price_decimal": "179.21", "gross_minor": 71683, "comm_minor": 250, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-22", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.049793339"), "statement_price_decimal": "179.21", "gross_minor": 18813, "comm_minor": 65, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # 05/27 CRM
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-27", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("10"), "statement_price_decimal": "183.50", "gross_minor": 183500, "comm_minor": 642, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-27", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("9"), "statement_price_decimal": "180.22", "gross_minor": 162194, "comm_minor": 567, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-27", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.111339233"), "statement_price_decimal": "180.22", "gross_minor": 20028, "comm_minor": 70, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # 05/29 CRM, ACN, CORT, ETHA, MA, SGOV
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("19"), "statement_price_decimal": "184.85", "gross_minor": 351218, "comm_minor": 1229, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("0.174854333"), "statement_price_decimal": "184.85", "gross_minor": 3232, "comm_minor": 11, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("5"), "statement_price_decimal": "187.50", "gross_minor": 93750, "comm_minor": 328, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "SELL", "ticker": "ACN", "qty_dec": Decimal("1"), "statement_price_decimal": "186.83", "gross_minor": 18683, "comm_minor": 65, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "BUY", "ticker": "ACN", "qty_dec": Decimal("1"), "statement_price_decimal": "182.85", "gross_minor": 18285, "comm_minor": 63, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "BUY", "ticker": "CORT", "qty_dec": Decimal("1"), "statement_price_decimal": "68.91", "gross_minor": 6891, "comm_minor": 24, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "BUY", "ticker": "ETHA", "qty_dec": Decimal("100"), "statement_price_decimal": "15.39", "gross_minor": 153898, "comm_minor": 538, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "BUY", "ticker": "MA", "qty_dec": Decimal("1"), "statement_price_decimal": "500.00", "gross_minor": 50000, "comm_minor": 175, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-05", "trade_date": "2026-05-29", "movement_type": "BUY", "ticker": "SGOV", "qty_dec": Decimal("1"), "statement_price_decimal": "100.68", "gross_minor": 10068, "comm_minor": 35, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # Depósitos en efectivo (Deposit & Withdrawals)
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-06", "movement_type": "CASH_IN", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 43208, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "b0ef26fe-24e7-46ce-9f37-30522ac954de", "notes": "Journal Entry(Cash) deposit"},
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-13", "movement_type": "CASH_IN", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 109837, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "f5115793-af34-4edd-875b-72f2a7b5e525", "notes": "Journal Entry(Cash) deposit"},
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-13", "movement_type": "CASH_IN", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 120420, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "5304a7e8-4154-4112-b1fb-5655538ee85c", "notes": "Journal Entry(Cash) deposit"},
    # High-Yield Cash Sweep (net_cash_signed en centavos: -1, +1, -1, +1)
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-14", "movement_type": "INTERNAL_TRANSFER", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 1, "comm_minor": 0, "other_fees_minor": 0, "net_cash_signed": -1, "ext_ref": "4f82b251-f69b-4a96-a25c-c2e79ab2bcb5", "notes": "High-Yield Cash Sweep banking_id=019e27ea-1645-236a-3133-34bfebd33bed"},
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-19", "movement_type": "INTERNAL_TRANSFER", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 1, "comm_minor": 0, "other_fees_minor": 0, "net_cash_signed": 1, "ext_ref": "45eba680-ebbf-4d35-b292-4d4f82976dc8", "notes": "High-Yield Cash Sweep banking_id=019e41a0-9dce-db4b-a95d-91b23ea9e300"},
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-26", "movement_type": "INTERNAL_TRANSFER", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 1, "comm_minor": 0, "other_fees_minor": 0, "net_cash_signed": -1, "ext_ref": "e6c57e32-8cf2-44b0-a638-3af0eb417274", "notes": "High-Yield Cash Sweep banking_id=019e6652-2550-5485-cfc7-c232c73e3883"},
    {"kind": "CASH", "period": "2026-05", "trade_date": "2026-05-28", "movement_type": "INTERNAL_TRANSFER", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 1, "comm_minor": 0, "other_fees_minor": 0, "net_cash_signed": 1, "ext_ref": "f22657a5-bcd5-4ce6-b049-261d297c5eb6", "notes": "High-Yield Cash Sweep banking_id=019e7071-01d0-0355-17bf-18e91fdcc818"},
]


def to_nanos(dec: Decimal) -> int:
    return int((dec * Decimal("1000000000")).quantize(Decimal("1")))


def calc_net_cash_impact(item: dict) -> int:
    mtype = item["movement_type"]
    gross = item["gross_minor"]
    total_fees = item["comm_minor"] + item["other_fees_minor"]
    if mtype == "INTERNAL_TRANSFER" and "net_cash_signed" in item:
        return item["net_cash_signed"]
    if mtype in ("BUY", "CASH_OUT", "WITHHOLDING", "FEE"):
        return -(gross + total_fees)
    if mtype in ("SELL", "CASH_IN", "DIVIDEND", "INTEREST"):
        return gross - total_fees
    return 0


def make_dedup_key(
    account_id: int,
    trade_date: str,
    movement_type: str,
    ticker: str | None,
    qty_nanos: int,
    gross_minor: int,
    comm_minor: int,
    ext_ref: str | None = None,
) -> str:
    t = (ticker or "CASH").upper()
    if movement_type in ("BUY", "SELL"):
        return f"{account_id}|{trade_date}|{movement_type}|{t}|{qty_nanos}|{gross_minor}|{comm_minor}"
    return f"{account_id}|{trade_date}|{movement_type}|{t}|{gross_minor}|{ext_ref or 'NO_REF'}"


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        print("=== 1. PREVISUALIZACIÓN OPERACIONES DIARIAS (MAYO 2026) ===")
        for tr in DAILY_TRADES:
            qty_nanos = to_nanos(tr["qty_dec"])
            net_cash = calc_net_cash_impact(tr)
            dkey = make_dedup_key(
                ACCOUNT_ID, tr["trade_date"], tr["movement_type"], tr["ticker"],
                qty_nanos, tr["gross_minor"], tr["comm_minor"]
            )
            print(
                f"  {tr['trade_date']} | {tr['movement_type']:<4} {tr['ticker']:<4} | "
                f"qty={qty_nanos:>12} | net_cash={net_cash:>7} | key={dkey}"
            )
            if not DRY_RUN:
                with conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO instruments (ticker, currency, cusip, exchange_name, asset_type)
                        VALUES (?, 'USD', ?, ?, ?)
                        """,
                        (tr["ticker"], tr["cusip"], tr["exchange_name"], tr["asset_type"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO movements (
                            account_id, daily_source_file, reconciliation_status,
                            trade_date, trade_time_et, settle_date, movement_type,
                            ticker, quantity_nanos, execution_price_decimal,
                            gross_amount_minor, commission_minor, other_fees_minor,
                            net_cash_impact_minor, currency, broker_order_id,
                            execution_capacity, executing_venue, dedup_key, status
                        )
                        VALUES (?, ?, 'daily_only', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD', ?, ?, ?, ?, 'active')
                        """,
                        (
                            ACCOUNT_ID, tr["daily_source_file"], tr["trade_date"],
                            tr["trade_time_et"], tr["settle_date"], tr["movement_type"],
                            tr["ticker"], qty_nanos, tr["execution_price_decimal"],
                            tr["gross_minor"], tr["comm_minor"], tr["other_fees_minor"],
                            net_cash, tr["broker_order_id"], tr["execution_capacity"],
                            tr["executing_venue"], dkey,
                        ),
                    )

        print("\n=== 2. PREVISUALIZACIÓN CONCILIACIÓN ESTADO MENSUAL (MAYO 2026) ===")
        for item in MONTHLY_ITEMS:
            raw_nanos = to_nanos(item["qty_dec"])
            db_nanos = None if item["kind"] == "CASH" or raw_nanos == 0 else raw_nanos
            net_cash = calc_net_cash_impact(item)
            dkey = make_dedup_key(
                ACCOUNT_ID, item["trade_date"], item["movement_type"], item["ticker"],
                raw_nanos, item["gross_minor"], item["comm_minor"], item["ext_ref"]
            )
            print(
                f"  {item['trade_date']} | {item['movement_type']:<17} {item['ticker'] or 'CASH':<4} | "
                f"qty_db={str(db_nanos):<12} | net_cash={net_cash:>7} | key={dkey}"
            )
            if not DRY_RUN:
                with conn:
                    existing = conn.execute(
                        """
                        SELECT movement_id, statement_price_decimal, reconciliation_status
                        FROM movements
                        WHERE account_id = ? AND dedup_key = ? AND status = 'active'
                        """,
                        (ACCOUNT_ID, dkey),
                    ).fetchone()
                    if existing:
                        conn.execute(
                            """
                            UPDATE movements
                            SET statement_price_decimal = COALESCE(?, statement_price_decimal),
                                reconciliation_status = 'reconciled',
                                updated_at = datetime('now')
                            WHERE movement_id = ?
                            """,
                            (item["statement_price_decimal"], existing["movement_id"]),
                        )
                        conn.execute(
                            """
                            INSERT INTO movement_audit (
                                movement_id, action, previous_values_json, new_values_json, reason
                            )
                            VALUES (?, 'UPDATE', ?, ?, ?)
                            """,
                            (
                                existing["movement_id"],
                                json.dumps({
                                    "statement_price_decimal": existing["statement_price_decimal"],
                                    "reconciliation_status": existing["reconciliation_status"],
                                }),
                                json.dumps({
                                    "statement_price_decimal": item["statement_price_decimal"],
                                    "reconciliation_status": "reconciled",
                                }),
                                f"Conciliado con estado mensual {item['period']}",
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO movements (
                                account_id, reconciliation_status, trade_date, movement_type,
                                ticker, quantity_nanos, statement_price_decimal,
                                gross_amount_minor, commission_minor, other_fees_minor,
                                net_cash_impact_minor, currency, external_ref_id, notes, dedup_key, status
                            )
                            VALUES (?, 'statement_only', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD', ?, ?, ?, 'active')
                            """,
                            (
                                ACCOUNT_ID, item["trade_date"], item["movement_type"],
                                item["ticker"], db_nanos, item["statement_price_decimal"],
                                item["gross_minor"], item["comm_minor"], item["other_fees_minor"],
                                net_cash, item["ext_ref"], item["notes"], dkey,
                            ),
                        )

        if DRY_RUN:
            print("\nDRY_RUN=True: no se insertó nada. Cambia DRY_RUN = False para aplicar.")
        else:
            pos = conn.execute("SELECT * FROM v_current_positions ORDER BY ticker").fetchall()
            cf = conn.execute("SELECT * FROM v_monthly_cash_flow ORDER BY ym").fetchall()
            print("\n=== POSICIONES ACTUALES (v_current_positions) ===")
            for p in pos:
                print(f"  {p['ticker']:<6} | qty={p['net_quantity']} ({p['net_quantity_nanos']} nanos) | movs={p['movement_count']}")
            print("\n=== FLUJO MENSUAL (v_monthly_cash_flow) ===")
            for c in cf:
                print(
                    f"  {c['ym']} | in={c['cash_in_minor']} | out={c['cash_out_minor']} | "
                    f"buy={c['buy_gross_minor']} | sell={c['sell_gross_minor']} | "
                    f"div={c['dividend_minor']} | wh={c['withholding_minor']} | "
                    f"fees={c['total_fees_minor']} | net_cash={c['net_cash_impact_minor']}"
                )
    finally:
        conn.close()


if __name__ == "__main__":
    main()