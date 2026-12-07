"""评测运行器：同一份标注数据，跑 Agent 工作流或单轮基线，输出可对比的报告。

用法：
    python -m evals.run_eval --mode agent                 # 真实调用大模型
    python -m evals.run_eval --mode both                  # Agent 与单轮基线对比
    AGENT_MOCK=true python -m evals.run_eval --mock       # 离线跑通流程，不花钱
    python -m evals.run_eval --case tech_backend_fastapi  # 只跑单条

退出码：阈值不达标返回 1，可直接接 CI。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _run_agent_case(case: dict[str, Any]) -> dict[str, Any]:
    from app.agent.graph import run_agent
    from evals import metrics

    started = time.time()
    result = run_agent(case["jd"], case["resume"], case["job_type"])
    elapsed = time.time() - started
    verdict = metrics.evaluate(result.optimized_text, case["resume"], case["expect"])

    return {
        "id": case["id"],
        "mode": "agent",
        "passed": verdict["passed"],
        "failures": verdict["failures"],
        "warnings": verdict["warnings"],
        "metrics": verdict["metrics"],
        "agent_scores": result.scores,
        "iterations": result.iterations,
        "degraded": result.degraded,
        "degraded_reason": result.degraded_reason,
        "tokens": result.tokens,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "elapsed_s": round(elapsed, 2),
        "output": result.optimized_text,
    }


def _run_legacy_case(case: dict[str, Any]) -> dict[str, Any]:
    from app.services.llm import optimize_resume
    from evals import metrics

    started = time.time()
    optimized, _interview, _review, tokens = optimize_resume(
        case["jd"], case["resume"], case["job_type"]
    )
    elapsed = time.time() - started
    verdict = metrics.evaluate(optimized, case["resume"], case["expect"])

    return {
        "id": case["id"],
        "mode": "legacy",
        "passed": verdict["passed"],
        "failures": verdict["failures"],
        "warnings": verdict["warnings"],
        "metrics": verdict["metrics"],
        "agent_scores": {},
        "iterations": 1,
        "degraded": False,
        "degraded_reason": "",
        "tokens": tokens,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "elapsed_s": round(elapsed, 2),
        "output": optimized,
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    if total == 0:
        return {"total": 0}

    passed = sum(1 for r in results if r["passed"])
    fabricated = sum(1 for r in results if r["metrics"]["fabricated_metrics"])
    degraded = sum(1 for r in results if r["degraded"])
    coverage = [r["metrics"]["expect_keyword_coverage"] for r in results]

    reasons = Counter()
    for r in results:
        for failure in r["failures"]:
            reasons[failure.split("：")[0]] += 1

    return {
        "total": total,
        "pass_rate": round(passed / total, 3),
        "fabrication_rate": round(fabricated / total, 3),
        "degraded_rate": round(degraded / total, 3),
        "avg_keyword_coverage": round(sum(coverage) / total, 3),
        "avg_iterations": round(sum(r["iterations"] for r in results) / total, 2),
        "total_tokens": sum(r["tokens"] for r in results),
        "total_prompt_tokens": sum(r.get("prompt_tokens", 0) for r in results),
        "total_completion_tokens": sum(r.get("completion_tokens", 0) for r in results),
        "avg_tokens": round(sum(r["tokens"] for r in results) / total),
        "avg_elapsed_s": round(sum(r["elapsed_s"] for r in results) / total, 2),
        "failure_reasons": dict(reasons),
    }


def render_markdown(all_results: dict[str, list[dict[str, Any]]], summaries: dict[str, dict[str, Any]],
                    thresholds: dict[str, float], mock: bool) -> str:
    lines: list[str] = []
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines.append(f"# 评测报告（{stamp}{'，离线桩模式' if mock else ''}）")
    lines.append("")

    if len(summaries) > 1:
        lines.append("## 汇总对比")
        lines.append("")
        lines.append("| 指标 | " + " | ".join(summaries.keys()) + " |")
        lines.append("|---|" + "---|" * len(summaries))
        rows = [
            ("通过率", "pass_rate", "{:.0%}"),
            ("编造量化指标比例", "fabrication_rate", "{:.0%}"),
            ("降级交付比例", "degraded_rate", "{:.0%}"),
            ("必覆盖关键词平均覆盖率", "avg_keyword_coverage", "{:.0%}"),
            ("平均修复轮次", "avg_iterations", "{:.2f}"),
            ("总 token", "total_tokens", "{:.0f}"),
            ("单次平均 token", "avg_tokens", "{:.0f}"),
            ("平均耗时（秒）", "avg_elapsed_s", "{:.2f}"),
        ]
        for label, key, fmt in rows:
            cells = [fmt.format(summaries[m].get(key, 0)) for m in summaries]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")

    for mode, results in all_results.items():
        summary = summaries[mode]
        lines.append(f"## {mode} 明细（通过 {summary.get('pass_rate', 0):.0%}，"
                     f"共 {summary.get('total', 0)} 条）")
        lines.append("")
        lines.append("| 样本 | 结果 | 关键词覆盖 | 编造指标 | 轮次 | token | 耗时 | 失败原因 |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for r in results:
            failures = "；".join(r["failures"]) if r["failures"] else "-"
            if r["degraded"]:
                failures = f"[降级] {r['degraded_reason']}；{failures}"
            lines.append(
                f"| {r['id']} | {'通过' if r['passed'] else '未通过'} | "
                f"{r['metrics']['expect_keyword_coverage']:.0%} | "
                f"{'、'.join(r['metrics']['fabricated_metrics']) or '-'} | "
                f"{r['iterations']} | {r['tokens']} | {r['elapsed_s']}s | {failures} |"
            )
        lines.append("")

        if summary.get("failure_reasons"):
            lines.append("失败原因分布：" + "，".join(
                f"{k} ×{v}" for k, v in summary["failure_reasons"].items()))
            lines.append("")

    lines.append("## 阈值")
    lines.append("")
    for key, value in thresholds.items():
        lines.append(f"- {key}: {value}")
    return "\n".join(lines)


def rescore(detail_path: Path, thresholds: dict[str, float], out_dir: Path) -> int:
    """不重新调用模型，用已保存的输出按当前指标重新打分。

    指标修正后用它复算历史结果，避免为了改指标再花一遍 token。
    """
    from evals import metrics
    from evals.dataset import get_case

    data = json.loads(detail_path.read_text(encoding="utf-8"))
    all_results: dict[str, list[dict[str, Any]]] = {}
    for mode, results in data["results"].items():
        updated = []
        for r in results:
            case = get_case(r["id"])
            verdict = metrics.evaluate(r.get("output", ""), case["resume"], case["expect"])
            new_r = dict(r)
            new_r.update({
                "passed": verdict["passed"],
                "failures": verdict["failures"],
                "warnings": verdict["warnings"],
                "metrics": verdict["metrics"],
            })
            updated.append(new_r)
        all_results[mode] = updated

    summaries = {mode: summarize(results) for mode, results in all_results.items()}
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    new_detail = out_dir / f"detail_rescored_{stamp}.json"
    new_detail.write_text(json.dumps(
        {"summaries": summaries, "thresholds": thresholds, "results": all_results},
        ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = out_dir / "latest.md"
    report_path.write_text(
        render_markdown(all_results, summaries, thresholds, mock=False), encoding="utf-8")

    print(f"=== 基于 {detail_path.name} 重新打分 ===")
    for mode, summary in summaries.items():
        print(f"{mode}: 通过率 {summary.get('pass_rate', 0):.0%}，"
              f"编造率 {summary.get('fabrication_rate', 0):.0%}，"
              f"降级率 {summary.get('degraded_rate', 0):.0%}，"
              f"平均轮次 {summary.get('avg_iterations', 0)}，"
              f"总 token {summary.get('total_tokens', 0)}，"
              f"平均耗时 {summary.get('avg_elapsed_s', 0)}s")
        for r in all_results[mode]:
            if not r["passed"]:
                print(f"  未通过 {r['id']}: {'；'.join(r['failures'])}")
    print(f"明细：{new_detail}")
    print(f"报告：{report_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="简历 Agent 评测")
    parser.add_argument("--mode", choices=["agent", "legacy", "both"], default="agent")
    parser.add_argument("--mock", action="store_true", help="离线桩模式，不请求大模型")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条")
    parser.add_argument("--case", default="", help="只跑指定样本 id，多个用逗号分隔")
    parser.add_argument("--out", default=str(RESULTS_DIR))
    parser.add_argument("--rescore", default="", help="不调用模型，用已有明细 JSON 按当前指标重新打分")
    parser.add_argument("--min-pass-rate", type=float, default=0.85)
    parser.add_argument("--max-fabrication-rate", type=float, default=0.0)
    parser.add_argument("--min-keyword-coverage", type=float, default=0.9)
    args = parser.parse_args()

    if args.mock:
        os.environ["AGENT_MOCK"] = "true"

    thresholds = {
        "min_pass_rate": args.min_pass_rate,
        "max_fabrication_rate": args.max_fabrication_rate,
        "min_keyword_coverage": args.min_keyword_coverage,
    }

    out_dir = Path(args.out)

    if args.rescore:
        return rescore(Path(args.rescore), thresholds, out_dir)

    from evals.dataset import CASES

    cases = list(CASES)
    if args.case:
        wanted = {c.strip() for c in args.case.split(",") if c.strip()}
        cases = [c for c in cases if c["id"] in wanted]
    if args.limit:
        cases = cases[: args.limit]

    modes = ["agent", "legacy"] if args.mode == "both" else [args.mode]
    if args.mock and "legacy" in modes:
        print("离线桩模式不支持单轮基线（基线没有桩实现），已跳过 legacy")
        modes = ["agent"]

    all_results: dict[str, list[dict[str, Any]]] = {m: [] for m in modes}
    for mode in modes:
        runner = _run_agent_case if mode == "agent" else _run_legacy_case
        print(f"=== 运行 {mode}，共 {len(cases)} 条 ===")
        for index, case in enumerate(cases, 1):
            try:
                result = runner(case)
            except Exception as e:  # 单条失败不中断整轮评测
                result = {
                    "id": case["id"], "mode": mode, "passed": False,
                    "failures": [f"运行异常：{type(e).__name__}: {e}"],
                    "warnings": [], "metrics": {
                        "expect_keyword_coverage": 0.0, "fabricated_metrics": [],
                        "fabricated_numbers": [], "markdown_hits": [], "length_ratio": 0.0,
                    },
                    "agent_scores": {}, "iterations": 0, "degraded": True,
                    "degraded_reason": "运行异常", "tokens": 0, "elapsed_s": 0.0, "output": "",
                }
            all_results[mode].append(result)
            mark = "OK " if result["passed"] else "FAIL"
            print(f"[{index}/{len(cases)}] {mark} {case['id']} "
                  f"覆盖 {result['metrics']['expect_keyword_coverage']:.0%} "
                  f"轮次 {result['iterations']} {result['elapsed_s']}s"
                  + (f" | {'；'.join(result['failures'])}" if result["failures"] else ""))

    summaries = {mode: summarize(results) for mode, results in all_results.items()}
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    detail_path = out_dir / f"detail_{args.mode}_{stamp}.json"
    detail_path.write_text(json.dumps(
        {"summaries": summaries, "thresholds": thresholds, "results": all_results},
        ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = out_dir / "latest.md"
    report_path.write_text(
        render_markdown(all_results, summaries, thresholds, args.mock), encoding="utf-8")

    print("\n=== 汇总 ===")
    for mode, summary in summaries.items():
        print(f"{mode}: 通过率 {summary.get('pass_rate', 0):.0%}，"
              f"编造率 {summary.get('fabrication_rate', 0):.0%}，"
              f"降级率 {summary.get('degraded_rate', 0):.0%}，"
              f"平均轮次 {summary.get('avg_iterations', 0)}，"
              f"总 token {summary.get('total_tokens', 0)}，"
              f"平均耗时 {summary.get('avg_elapsed_s', 0)}s")
    print(f"明细：{detail_path}")
    print(f"报告：{report_path}")

    violations: list[str] = []
    for mode, summary in summaries.items():
        if summary.get("pass_rate", 0) < args.min_pass_rate:
            violations.append(f"{mode} 通过率 {summary.get('pass_rate', 0):.0%} < {args.min_pass_rate:.0%}")
        if summary.get("fabrication_rate", 0) > args.max_fabrication_rate:
            violations.append(f"{mode} 编造率 {summary.get('fabrication_rate', 0):.0%} > {args.max_fabrication_rate:.0%}")
        if summary.get("avg_keyword_coverage", 0) < args.min_keyword_coverage:
            violations.append(f"{mode} 关键词覆盖 {summary.get('avg_keyword_coverage', 0):.0%} < {args.min_keyword_coverage:.0%}")

    if violations:
        print("\n阈值未达标：")
        for v in violations:
            print(f"  - {v}")
        return 1
    print("\n阈值全部达标")
    return 0


if __name__ == "__main__":
    sys.exit(main())
