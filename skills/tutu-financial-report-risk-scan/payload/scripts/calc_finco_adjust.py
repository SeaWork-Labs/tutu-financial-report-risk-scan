#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
合并范围含金融子公司（集团财务公司 / 汽车金融 / 融资租赁 / 小贷 / 消金等）时的口径剥离。

问题：这类子公司把银行型科目并入合并现金流量表的「经营活动」段，
      使经营现金流（OCF）与净现比在方向上失真：
        · 客户存款和同业存放款项净增加额（正 = 现金流入）
        · 客户贷款及垫款净增加额        （正 = 现金流出）
        · 存放中央银行和同业款项净增加额（正 = 现金流出）
      同一机制可同时制造「虚高」与「虚低」——单期不可判，必须剥离后双列。

公式（符号约定即上表，输入一律填报表原值，勿自行改符号）：
      金融业务净贡献 = 存款净增加额 − 贷款净增加额 − 存放同业净增加额
      剥离后主业 OCF = OCF − 金融业务净贡献
      净现比(剥离)   = 剥离后主业 OCF ÷ 净利润（分母口径见输出，归母/合并并列）

用法：
  python calc_finco_adjust.py <finco_data.json> [--json]
  python calc_finco_adjust.py --self-test

输入 JSON（单位自定，全表统一；缺项省略，禁填 0 伪装）：
{
  "company": "示例公司",
  "unit": "亿元",
  "periods": [
    {"period": "2025",
     "ocf": 615.2220,
     "net_profit_parent": 823.2007,
     "net_profit": 853.1032,
     "deposit_net_increase": -50.9927,
     "loan_net_increase": -8.4811,
     "due_from_banks_net_increase": 128.4727,
     "cash": 516.9061,
     "due_from_banks_balance": 990.9619,
     "absorbed_deposits": 180.3838,
     "interest_bearing_debt": 0.0}
  ]
}

输出：①现金流剥离表（净现比默认以归母净利为分母，缺归母时用合并净利并标注）
      ②合并净利口径补充表（两分母并列，防口径混用）
      ③现金类资产与净现金（粗）表 + 判定提示。
纯标准库，Python 3.8+。
"""
import argparse
import json
import sys

# 自证样本：贵州茅台 2025 年报 / 2026 半年报（合并口径，亿元）
SELF_TEST = {
    "company": "贵州茅台（自证样本）",
    "unit": "亿元",
    "periods": [
        {"period": "2025", "ocf": 615.2220, "net_profit_parent": 823.2007, "net_profit": 853.1032,
         "deposit_net_increase": -50.9927, "loan_net_increase": -8.4811,
         "due_from_banks_net_increase": 128.4727, "cash": 516.9061,
         "due_from_banks_balance": 990.9619, "absorbed_deposits": 180.3838},
        {"period": "2026H1", "ocf": 706.9075, "net_profit_parent": None, "net_profit": 460.3333,
         "deposit_net_increase": 73.83, "loan_net_increase": -11.7042,
         "due_from_banks_net_increase": -218.9545, "cash": None,
         "due_from_banks_balance": 1410.84, "absorbed_deposits": 254.2632},
    ],
}

FIELDS = [
    ("ocf", "经营活动现金流量净额"),
    ("deposit_net_increase", "客户存款和同业存放款项净增加额"),
    ("loan_net_increase", "客户贷款及垫款净增加额"),
    ("due_from_banks_net_increase", "存放中央银行和同业款项净增加额"),
    ("cash", "货币资金"),
    ("due_from_banks_balance", "拆出资金"),
    ("absorbed_deposits", "吸收存款及同业存放"),
    ("interest_bearing_debt", "有息负债"),
]


def div(a, b):
    if a is None or b in (None, 0):
        return None
    return a / b


def fmt(v, nd=2):
    return "—" if v is None else f"{v:,.{nd}f}"


def analyse(item):
    ocf = item.get("ocf")
    if ocf is None:
        raise ValueError(f"期间 {item.get('period')} 缺 ocf，禁继续")
    dep = item.get("deposit_net_increase") or 0.0
    loan = item.get("loan_net_increase") or 0.0
    due = item.get("due_from_banks_net_increase") or 0.0

    fin = dep - loan - due
    core = ocf - fin
    ni_p = item.get("net_profit_parent")
    ni_t = item.get("net_profit")
    ni_main = ni_p if ni_p is not None else ni_t

    cash_like = None
    if item.get("cash") is not None or item.get("due_from_banks_balance") is not None:
        cash_like = (item.get("cash") or 0.0) + (item.get("due_from_banks_balance") or 0.0)
    net_cash = None
    if cash_like is not None:
        net_cash = cash_like - (item.get("absorbed_deposits") or 0.0) - (item.get("interest_bearing_debt") or 0.0)

    share = div(fin, ocf)
    if share is None:
        level = "无法判定（OCF 为 0 或缺）"
    elif abs(share) >= 0.20:
        level = "🔴 必须剥离——金融业务对 OCF 的扰动 ≥20%，未剥离结论不可用"
    elif abs(share) >= 0.05:
        level = "🟠 建议剥离——扰动 5%–20%，会改变净现比的判断"
    else:
        level = "🟢 扰动 <5%，可并列原值并注明未剥离"

    return {
        "period": item.get("period"),
        "ocf": ocf,
        "fin_contribution": fin,
        "core_ocf": core,
        "ni_main": ni_main,
        "ni_main_basis": "归母" if ni_p is not None else ("合并" if ni_t is not None else None),
        "ratio_raw": div(ocf, ni_main),
        "ratio_adj": div(core, ni_main),
        "ratio_raw_total": div(ocf, ni_t) if ni_t is not None else None,
        "ratio_adj_total": div(core, ni_t) if ni_t is not None else None,
        "cash": item.get("cash"),
        "due_from_banks_balance": item.get("due_from_banks_balance"),
        "absorbed_deposits": item.get("absorbed_deposits"),
        "cash_like": cash_like,
        "net_cash": net_cash,
        "fin_share": share,
        "level": level,
        "missing": [label for k, label in FIELDS if item.get(k) is None],
    }


def render(data):
    unit = data.get("unit", "")
    print("=" * 104)
    print(f"金融子公司口径剥离 — {data.get('company', '(未命名)')}   单位：{unit}")
    print("=" * 104)
    rows = [analyse(p) for p in data["periods"]]

    print(f"{'期间':<8}{'OCF':>13}{'金融净贡献':>14}{'剥离后OCF':>13}"
          f"{'净现比(原)':>12}{'净现比(剥离)':>14}{'分母':>6}")
    print("-" * 104)
    for r in rows:
        print(f"{str(r['period']):<8}{fmt(r['ocf']):>13}{fmt(r['fin_contribution']):>14}"
              f"{fmt(r['core_ocf']):>13}{fmt(r['ratio_raw'], 3):>12}{fmt(r['ratio_adj'], 3):>14}"
              f"{str(r['ni_main_basis'] or '—'):>6}")

    if any(r["ratio_adj_total"] is not None for r in rows):
        print("-" * 104)
        print("合并净利口径补充（两分母并列，禁与上表混用）：")
        for r in rows:
            if r["ratio_adj_total"] is not None:
                print(f"  {str(r['period']):<8}净现比(原/合并) {fmt(r['ratio_raw_total'], 3):>6}"
                      f"   净现比(剥离/合并) {fmt(r['ratio_adj_total'], 3):>6}")

    print("-" * 104)
    print(f"{'期间':<8}{'货币资金':>13}{'拆出资金':>12}{'现金类资产':>12}{'吸收存款':>12}{'净现金(粗)':>13}")
    for r in rows:
        print(f"{str(r['period']):<8}{fmt(r['cash']):>13}{fmt(r['due_from_banks_balance']):>12}"
              f"{fmt(r['cash_like']):>12}{fmt(r['absorbed_deposits']):>12}{fmt(r['net_cash']):>13}")

    print("-" * 104)
    for r in rows:
        print(f"[{r['period']}] {r['level']}")
        if r["missing"]:
            print(f"    缺项：{'、'.join(r['missing'])}（缺项按 0 参与计算时必须在此列明，禁静默）")
    print()
    print("口径铁律：① 三个银行型科目一律填报表原值，符号不可自行翻转；")
    print("          ② 吸收存款＝对外部成员单位的负债（内部已抵消），计入净现金扣减项；")
    print("          ③ 拆出资金与货币资金同属现金类资产，只看货币资金会低估现金储备；")
    print("          ④ 资产负债表「拆出资金」变动 ≠ 现金流量表「存放同业」，同业存单/定存在")
    print("             经营与投资活动间切换，公告不披露拆分 → 只能标「口径未披露」，禁反推。")
    return rows


def self_test():
    rows = render(SELF_TEST)
    d = {r["period"]: r for r in rows}
    checks = [
        ("2025 金融净贡献", d["2025"]["fin_contribution"], -170.9843, 0.02),
        ("2025 剥离后 OCF", d["2025"]["core_ocf"], 786.2063, 0.05),
        ("2025 净现比(归母)", d["2025"]["ratio_adj"], 0.9551, 0.001),
        ("2025 净现比(合并)", d["2025"]["ratio_adj_total"], 0.9216, 0.001),
        ("2026H1 金融净贡献", d["2026H1"]["fin_contribution"], 304.4887, 0.02),
        ("2026H1 剥离后 OCF", d["2026H1"]["core_ocf"], 402.4188, 0.05),
        ("2026H1 净现比(合并)", d["2026H1"]["ratio_adj_total"], 0.8742, 0.001),
    ]
    bad = 0
    print("\n" + "=" * 104)
    print("自证（对照贵州茅台一手年报已入账值）")
    print("=" * 104)
    for name, got, want, tol in checks:
        ok = got is not None and abs(got - want) <= tol
        bad += 0 if ok else 1
        print(f"  {'PASS' if ok else 'FAIL'}  {name:<18} got={fmt(got, 4):>12}  want={want:>10.4f}")
    print(f"\n结论：{'全部通过' if bad == 0 else f'{bad} 项未通过'}")
    return 0 if bad == 0 else 1


def main():
    ap = argparse.ArgumentParser(description="金融子公司并表时的 OCF / 净现比 / 净现金口径剥离")
    ap.add_argument("data", nargs="?", help="输入 JSON 路径")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    ap.add_argument("--self-test", action="store_true", help="跑内置自证样本")
    args = ap.parse_args()

    if args.self_test:
        sys.exit(self_test())
    if not args.data:
        ap.print_help()
        sys.exit(2)
    with open(args.data, encoding="utf-8") as f:
        data = json.load(f)
    if not data.get("periods"):
        print("[ERR] periods 为空", file=sys.stderr)
        sys.exit(2)
    rows = render(data)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
