"""Generate the synthetic dataset.

    python -m data_generator.generate --out data/synthetic

Deterministic for a given seed. Writes messy source files (three sales layouts plus master
files), MANIFEST.json (content hashes, defect counts) and ground_truth.json (the
patterns deliberately planted, used only by tests).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from data_generator import reference as ref


def _pick(rng, items, p=None):
    return items[rng.choice(len(items), p=p)]


def make_markets() -> pd.DataFrame:
    return pd.DataFrame([{"market_id": m[0], "market_name": m[1], "region": m[2], "currency_code": m[3]} for m in ref.MARKETS])


def make_products(rng, n: int) -> pd.DataFrame:
    cats = list(ref.CATEGORIES)
    share = np.array([ref.CATEGORIES[c][3] for c in cats])
    rows = []
    for i in range(n):
        cat = _pick(rng, cats, share / share.sum())
        subs, median, cost_ratio, _, _ = ref.CATEGORIES[cat]
        sub, brand = _pick(rng, subs), _pick(rng, ref.BRANDS)
        price = round(float(median * rng.lognormal(0, 0.45)), 2)
        rows.append({"product_id": f"P{i + 1:04d}", "product_name": f"{brand} {sub} {_pick(rng, ['Classic', 'Select', 'Family', 'Zero', 'Organic', 'Everyday'])} {i + 1:03d}",
                     "category": cat, "subcategory": sub, "brand": brand, "pack_size": _pick(rng, ["Single", "4-pack", "6-pack", "12-pack"]),
                     "base_price_usd": price, "standard_cost_usd": round(price * cost_ratio * float(rng.uniform(0.9, 1.1)), 2),
                     "popularity": float(rng.pareto(1.6) + 0.25)})
    return pd.DataFrame(rows)


def make_distributors(rng) -> pd.DataFrame:
    rows, k = [], 0
    for m in ref.MARKETS:
        for _ in range(m[7]):
            rows.append({"distributor_id": f"D{k + 1:03d}", "distributor_name": f"{ref.DISTRIBUTOR_NAMES[k]} Distribution",
                         "market_id": m[0], "tier": _pick(rng, ["Platinum", "Gold", "Silver"], [0.25, 0.45, 0.30])})
            k += 1
    return pd.DataFrame(rows)


def make_accounts(rng, distributors: pd.DataFrame) -> pd.DataFrame:
    types = [t[0] for t in ref.ACCOUNT_TYPES]
    probs = [t[1] for t in ref.ACCOUNT_TYPES]
    size = {t[0]: t[2] for t in ref.ACCOUNT_TYPES}
    rows, used = [], set()
    for m in ref.MARKETS:
        dists = distributors.loc[distributors.market_id == m[0], "distributor_id"].tolist()
        for j in range(m[8]):
            kind = _pick(rng, types, probs)
            while True:
                name = f"{_pick(rng, ref.NAME_A)} {_pick(rng, ref.NAME_B[kind])} {m[0]}"
                if name not in used:
                    used.add(name)
                    break
            rows.append({"account_id": f"A{len(rows) + 1:04d}", "account_name": name, "account_type": kind, "market_id": m[0],
                         "distributor_id": dists[j % len(dists)], "weight": float(size[kind] * rng.lognormal(0, 0.6)),
                         "base_discount": float(rng.uniform(0.0, 0.09))})
    return pd.DataFrame(rows)


def make_promotions(rng) -> pd.DataFrame:
    """Non-overlapping per market+category so each sale matches at most one promotion."""
    rows = []
    for m in ref.MARKETS:
        for cat in ref.CATEGORIES:
            start = pd.Timestamp(ref.START) + pd.Timedelta(days=int(rng.integers(40, 150)))
            while start < pd.Timestamp(ref.END) - pd.Timedelta(days=35):
                length = int(rng.integers(10, 22))
                effective = rng.random() > 0.25
                rows.append({"promotion_id": f"PR{len(rows) + 1:04d}", "promotion_name": f"{cat} {_pick(rng, ['Spotlight', 'Multi-buy', 'Seasonal Saver', 'Launch Offer'])} {start:%b %Y}",
                             "market_id": m[0], "category": cat, "start_date": start.date(), "end_date": (start + pd.Timedelta(days=length - 1)).date(),
                             "discount_pct": round(float(rng.uniform(0.08, 0.25)), 2), "spend_usd": int(rng.integers(3, 30)) * 500,
                             "uplift": float(rng.uniform(1.5, 2.4)) if effective else float(rng.uniform(0.95, 1.05))})
                start += pd.Timedelta(days=length + int(rng.integers(120, 240)))
    return pd.DataFrame(rows)


def make_pricing(rng, products: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for m in ref.MARKETS:
        fx, idx = ref.FX_USD[m[3]], m[6]
        second = pd.Timestamp("2025-12-01") if m[0] != "BR" else pd.Timestamp("2025-10-01")
        for p in products.itertuples():
            local = p.base_price_usd * idx / fx * float(rng.uniform(0.96, 1.04))
            rows.append((p.product_id, m[0], pd.Timestamp(ref.START), local, m[3]))
            local *= 1 + float(rng.normal(0.035, 0.015))
            rows.append((p.product_id, m[0], second, local, m[3]))
            if rng.random() < 0.12:  # an off-cycle change
                when = pd.Timestamp("2026-02-01") + pd.DateOffset(months=int(rng.integers(0, 10)))
                local *= 1 + float(_pick(rng, [-0.12, -0.08, 0.07, 0.15, 0.22]))
                rows.append((p.product_id, m[0], when, local, m[3]))
    df = pd.DataFrame(rows, columns=["product_id", "market_id", "effective_from", "list_price_local", "currency_code"])
    df["list_price_local"] = df["list_price_local"].round(2)
    return df


def make_sales(rng, n, products, accounts, distributors, promotions, pricing):
    days = pd.date_range(ref.START, ref.END)
    nd = len(days)
    t = np.arange(nd) / 365.0
    month = days.month.to_numpy()
    season = 1 + 0.10 * np.cos((month - 12) / 12 * 2 * np.pi)
    weekday = np.where(days.day_of_week.to_numpy() < 5, 1.0, 0.55)
    share = {m[0]: m[4] for m in ref.MARKETS}
    growth = {m[0]: m[5] for m in ref.MARKETS}

    declining = sorted(rng.choice(accounts.account_id, 14, replace=False).tolist())
    rest = [a for a in accounts.account_id if a not in declining]
    growing = sorted(rng.choice(rest, 14, replace=False).tolist())
    weak_dist = [distributors[distributors.market_id == mk].distributor_id.iloc[0] for mk in ("GB", "DE")]

    w = np.zeros((len(accounts), nd))
    totals = accounts.groupby("market_id").weight.transform("sum")
    for i, a in enumerate(accounts.itertuples()):
        g = growth[a.market_id] + float(rng.normal(0, 0.05))
        trend = (1 + g) ** t
        if a.account_id in declining:
            trend *= np.where(t > 1.0, np.exp(-1.1 * (t - 1.0)), 1.0)
        if a.account_id in growing:
            trend *= np.where(t > 1.0, np.exp(0.7 * (t - 1.0)), 1.0)
        if a.distributor_id in weak_dist:
            trend *= np.where(t > 1.1, np.exp(-0.9 * (t - 1.1)), 1.0)
        if a.market_id == "BR":  # planted: Brazil weakens from July 2026
            trend *= np.where(days >= "2026-07-01", 0.72, 1.0)
        w[i] = share[a.market_id] * a.weight / totals.iloc[i] * trend * season * weekday
    flat = rng.choice(w.size, size=n, p=(w / w.sum()).ravel())
    acc_i, day_i = np.unravel_index(flat, w.shape)
    df = pd.DataFrame({"a": acc_i, "d": day_i})
    df["market_id"] = accounts.market_id.to_numpy()[acc_i]

    # product mix, shifted by season and by live promotions
    pcat = products.category.to_numpy()
    peak = np.array([ref.CATEGORIES[c][4] for c in pcat])
    promo_disc, promo_up = {}, {}
    for pr in promotions.itertuples():
        for d in range((pd.Timestamp(pr.start_date) - days[0]).days, (pd.Timestamp(pr.end_date) - days[0]).days + 1):
            promo_disc[(pr.market_id, d, pr.category)] = pr.discount_pct
            promo_up[(pr.market_id, d, pr.category)] = pr.uplift
    pop = products.popularity.to_numpy()
    prod_i = np.zeros(n, dtype=int)
    for (mk, d), idx in df.groupby(["market_id", "d"], sort=True).indices.items():
        p = pop * (1 + 0.25 * np.cos((month[d] - peak) / 12 * 2 * np.pi))
        for cat in ref.CATEGORIES:
            if (mk, d, cat) in promo_up:
                p = np.where(pcat == cat, p * promo_up[(mk, d, cat)], p)
        prod_i[idx] = rng.choice(len(products), size=len(idx), p=p / p.sum())
    df["p"] = prod_i
    df["date"] = days[df.d].as_unit("us")
    df["product_id"] = products.product_id.to_numpy()[prod_i]
    df["account_id"] = accounts.account_id.to_numpy()[acc_i]
    df["distributor_id"] = accounts.distributor_id.to_numpy()[acc_i]
    df["quantity"] = np.maximum(1, (rng.lognormal(4.3, 0.55, n) * np.sqrt(accounts.weight.to_numpy()[acc_i])).round()).astype(int)
    keys = zip(df.market_id, df.d, pcat[prod_i], strict=True)
    promo = np.array([promo_disc.get(k, 0.0) for k in keys])
    base = accounts.base_discount.to_numpy()[acc_i]
    df["discount_pct"] = np.clip(base * rng.uniform(0.5, 1.5, n) + promo, 0, 0.4).round(3)

    df = df.sort_values(["date", "account_id"], kind="stable").reset_index(drop=True)
    price = pricing.assign(effective_from=pricing.effective_from.dt.as_unit("us")).sort_values("effective_from")
    df = pd.merge_asof(df, price, left_on="date", right_on="effective_from", by=["product_id", "market_id"])
    df["unit_price"] = (df.list_price_local * rng.uniform(0.985, 1.015, n)).round(2)

    # planted: three accounts receive unusually deep discounts in Sep-Nov 2026
    deep = sorted(rng.choice([a for a in rest if a not in growing], 3, replace=False).tolist())
    pool = df.index[(df.account_id.isin(deep)) & (df.date >= "2026-09-01")]
    df.loc[pool, "discount_pct"] = rng.uniform(0.42, 0.65, len(pool)).round(3)
    # planted: products sold far below list in one market during Oct-Nov 2026
    recent = df[df.date >= "2026-10-01"].groupby(["product_id", "market_id"]).size()
    combos = recent[recent >= 8].index.tolist()
    chosen = [combos[i] for i in sorted(rng.choice(len(combos), min(6, len(combos)), replace=False))]
    for pid, mk in chosen:
        sel = (df.product_id == pid) & (df.market_id == mk) & (df.date >= "2026-10-01")
        df.loc[sel, "unit_price"] = (df.loc[sel, "unit_price"] * 0.62).round(2)
    df["transaction_id"] = [f"T{i + 1:07d}" for i in range(n)]
    truth = {"declining_accounts": declining, "growing_accounts": growing, "weak_distributors": weak_dist, "weak_market": "BR",
             "deep_discount_accounts": deep, "price_anomalies": [f"{p}|{m}" for p, m in chosen],
             "ineffective_promotions": promotions.loc[promotions.uplift < 1.1, "promotion_id"].tolist()}
    return df, truth


def make_targets(rng, sales, products, accounts):
    s = sales.merge(products[["product_id", "category"]], on="product_id")
    fx = s.currency_code.map(ref.FX_USD)
    s["net"] = s.quantity * s.unit_price * (1 - s.discount_pct) * fx
    s["month"] = s.date.dt.to_period("M").dt.to_timestamp()
    s["year"] = (s.month >= "2025-12-01").astype(int)
    yearly = s.groupby(["market_id", "category", "year"]).net.sum() / 12
    stretch = {m[0]: float(rng.uniform(0.96, 1.07)) for m in ref.MARKETS}
    rows = []
    for (mk, cat, yr), mean in yearly.items():
        for month in pd.date_range("2024-12-01" if yr == 0 else "2025-12-01", periods=12, freq="MS"):
            seas = 1 + 0.10 * np.cos((month.month - 12) / 12 * 2 * np.pi)
            rows.append({"market_id": mk, "category": cat, "target_month": month.date(), "target_revenue_usd": round(mean * seas * stretch[mk] * float(rng.uniform(0.97, 1.03)), 2)})
    return pd.DataFrame(rows)


def make_inventory(rng, sales):
    s = sales.assign(month=sales.date.dt.to_period("M"))
    avg = s.groupby(["product_id", "market_id"]).quantity.sum() / 24
    months = pd.period_range("2024-12", "2026-11", freq="M")
    parts = []
    for m in months:
        cover = rng.uniform(0.2, 2.6, len(avg))
        parts.append(pd.DataFrame({"snapshot_date": m.end_time.date(), "product_id": avg.index.get_level_values(0), "market_id": avg.index.get_level_values(1),
                                   "on_hand_units": (avg.to_numpy() * cover).round().astype(int), "safety_stock_units": np.maximum(1, (avg.to_numpy() * 0.5).round()).astype(int)}))
    return pd.concat(parts, ignore_index=True)


def inject_defects(rng, sales: pd.DataFrame):
    """Turn clean sales into source-like text rows with controlled defects."""
    s = pd.DataFrame({"transaction_id": sales.transaction_id, "date": sales.date, "distributor_id": sales.distributor_id, "account_id": sales.account_id,
                      "product_id": sales.product_id, "quantity": sales.quantity.astype(str), "unit_price": sales.unit_price.map("{:.2f}".format),
                      "discount_pct": sales.discount_pct, "currency": sales.currency_code})
    s["file_month"] = sales.date.dt.strftime("%Y-%m")
    s["date_text"] = s.date.dt.strftime("%Y-%m-%d")
    n = len(s)
    order = rng.permutation(n)
    pos = 0
    for code, count in ref.DEFECTS.items():
        ix = order[pos:pos + count]
        pos += count
        if code == "MISSING_PRODUCT_ID":
            s.loc[ix, "product_id"] = ""
        elif code == "INVALID_CURRENCY":
            s.loc[ix, "currency"] = rng.choice(["XXX", "ZZZ", "???"], count)
        elif code == "INVALID_NUMERIC":
            half = count // 2
            s.loc[ix[:half], "quantity"] = rng.choice(["N/A", "abc", "-5", "0"], half)
            s.loc[ix[half:], "unit_price"] = rng.choice(["free", "-1.00", "#REF!"], count - half)
        elif code == "INVALID_DATE":
            s.loc[ix, "date_text"] = rng.choice(["2025-13-45", "not a date", "31/02/2026"], count)
        elif code == "UNKNOWN_PRODUCT":
            s.loc[ix, "product_id"] = [f"P9{int(x):03d}" for x in rng.integers(0, 999, count)]
        elif code == "UNKNOWN_ACCOUNT":
            s.loc[ix, "account_id"] = [f"A9{int(x):03d}" for x in rng.integers(0, 999, count)]
    clean = order[pos:]
    # Repairable noise: the pipeline must fix these, not reject them.
    k = min(1500, (n - 2000) // 8)
    ix = clean[:k]
    s.loc[ix, "currency"] = s.loc[ix, "currency"].str.lower()
    ix = clean[k:2 * k]
    s.loc[ix, "product_id"] = " " + s.loc[ix, "product_id"].str.lower() + " "
    ix = clean[2 * k:3 * k]
    s.loc[ix, "quantity"] = s.loc[ix, "quantity"].astype(int).map("{:,}".format)
    ix = clean[3 * k:4 * k]
    s.loc[ix, "date_text"] = s.loc[ix, "date"].dt.strftime("%d/%m/%Y")
    ix = clean[4 * k:5 * k]
    s.loc[ix, "date_text"] = s.loc[ix, "date"].dt.strftime("%b %d, %Y")
    ix = clean[5 * k:6 * k]
    s.loc[ix, "date_text"] = s.loc[ix, "date"].dt.strftime("%Y%m%d")
    s["channel"] = rng.choice(["distributor", "retail", "excel"], n, p=[0.45, 0.35, 0.20])
    dup = s.loc[clean[-ref.DUPLICATE_ROWS:]].copy()
    return pd.concat([s, dup]).sort_index(kind="stable").reset_index(drop=True)


def _content_hash(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False, lineterminator="\n").encode()).hexdigest()


class Writer:
    def __init__(self, out: Path):
        self.out, self.files = out, {}

    def _record(self, df, rel):
        self.files[rel] = {"rows": len(df), "content_sha256": _content_hash(df)}
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def csv(self, df, rel):
        df.to_csv(self._record(df, rel), index=False, lineterminator="\n")

    def xlsx(self, df, rel):
        with pd.ExcelWriter(self._record(df, rel), engine="openpyxl") as xl:
            df.to_excel(xl, index=False, sheet_name="Export")
            xl.book.properties.created = datetime(2026, 12, 1)


def generate(out: Path, n_sales: int = 100_000, n_products: int = 500, seed: int = ref.SEED) -> dict:
    rng = np.random.default_rng(seed)
    if out.exists():
        for sub in ("master", "sales"):
            shutil.rmtree(out / sub, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    products = make_products(rng, n_products)
    distributors = make_distributors(rng)
    accounts = make_accounts(rng, distributors)
    promotions = make_promotions(rng)
    pricing = make_pricing(rng, products)
    sales, truth = make_sales(rng, n_sales, products, accounts, distributors, promotions, pricing)
    targets = make_targets(rng, sales, products, accounts)
    inventory = make_inventory(rng, sales)
    raw = inject_defects(rng, sales)

    w = Writer(out)
    w.csv(make_markets(), "master/markets.csv")
    w.csv(distributors, "master/distributors.csv")
    p = products.drop(columns=["popularity"]).copy()
    messy = rng.choice(n_products, max(6, n_products // 8), replace=False)
    p.loc[messy, "category"] = [_pick(rng, ref.CATEGORY_VARIANTS[c]) for c in p.loc[messy, "category"]]
    w.csv(pd.concat([p, p.iloc[:3]]), "master/products.csv")  # three repeated rows
    a = accounts.drop(columns=["weight", "base_discount"]).copy()
    a.loc[rng.choice(len(a), ref.MISSING_ACCOUNT_NAMES, replace=False), "account_name"] = ""
    w.csv(a, "master/accounts.csv")
    pr = pricing.copy()
    pr["effective_from"] = pr.effective_from.dt.strftime("%Y-%m-%d")
    w.csv(pr, "master/pricing.csv")
    w.csv(promotions.drop(columns=["uplift"]), "master/promotions.csv")
    w.csv(targets, "master/sales_targets.csv")
    w.csv(inventory, "master/inventory.csv")

    for (month, channel), g in raw.groupby(["file_month", "channel"], sort=True):
        if channel == "distributor":
            w.csv(pd.DataFrame({"txn_id": g.transaction_id, "txn_date": g.date_text, "distributor_code": g.distributor_id, "account_code": g.account_id, "sku": g.product_id,
                                "qty": g.quantity, "unit_price": g.unit_price, "discount_pct": (g.discount_pct * 100).round(1), "currency": g.currency}), f"sales/distributor/distributor_sales_{month}.csv")
        elif channel == "retail":
            w.csv(pd.DataFrame({"Transaction ID": g.transaction_id, "Transaction Date": g.date_text, "Retailer": g.account_id, "Product Code": g.product_id, "Units": g.quantity,
                                "Price": g.unit_price, "Disc Rate": g.discount_pct, "Curr": g.currency, "Supplied By": g.distributor_id}), f"sales/retail/retail_transactions_{month}.csv")
        else:
            w.xlsx(pd.DataFrame({"Invoice No": g.transaction_id, "Invoice Date": g.date_text, "Customer Code": g.account_id, "Partner": g.distributor_id, "Item": g.product_id,
                                 "Quantity Sold": g.quantity, "Unit Price": g.unit_price, "Discount %": (g.discount_pct * 100).round(1), "Currency Code": g.currency}), f"sales/excel/monthly_export_{month}.xlsx")
    manifest = {"notice": "Synthetic demonstration data. Not derived from any real company.", "seed": seed, "period": [str(ref.START), str(ref.END)],
                "counts": {"sales_rows_clean_basis": n_sales, "sales_rows_in_files": len(raw), "products": n_products, "accounts": len(accounts), "distributors": len(distributors),
                           "markets": len(ref.MARKETS), "promotions": len(promotions), "price_records": len(pricing), "targets": len(targets), "inventory_rows": len(inventory)},
                "expected_quality": {"rejected": ref.DEFECTS, "duplicates_removed": ref.DUPLICATE_ROWS, "loaded_sales": n_sales - sum(ref.DEFECTS.values()),
                                     "account_names_filled": ref.MISSING_ACCOUNT_NAMES, "duplicate_products": 3},
                "files": w.files}
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("data/synthetic"))
    ap.add_argument("--rows", type=int, default=100_000)
    ap.add_argument("--seed", type=int, default=ref.SEED)
    args = ap.parse_args()
    m = generate(args.out, args.rows, seed=args.seed)
    print(json.dumps({k: m[k] for k in ("seed", "counts", "expected_quality")}, indent=1))


if __name__ == "__main__":
    main()
