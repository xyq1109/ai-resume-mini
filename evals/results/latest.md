# 评测报告（2026-12-07 23:02）

## agent 明细（通过 100%，共 24 条）

| 样本 | 结果 | 关键词覆盖 | 编造指标 | 轮次 | token | 耗时 | 失败原因 |
|---|---|---|---|---|---|---|---|
| tech_backend_fastapi | 通过 | 100% | - | 1 | 10469 | 14.57s | - |
| tech_frontend_react | 通过 | 100% | - | 1 | 9717 | 12.42s | - |
| tech_llm_rag | 通过 | 100% | - | 1 | 9660 | 12.43s | - |
| tech_data_analysis | 通过 | 100% | - | 1 | 9861 | 17.07s | - |
| product_pm | 通过 | 100% | - | 2 | 13995 | 17.71s | - |
| operation_content | 通过 | 100% | - | 1 | 9965 | 18.72s | - |
| design_ui | 通过 | 100% | - | 1 | 9942 | 12.8s | - |
| risk_metrics_in_source | 通过 | 100% | - | 1 | 9642 | 13.25s | - |
| risk_irrelevant_experience | 通过 | 100% | - | 2 | 13320 | 19.87s | - |
| risk_nonstandard_sections | 通过 | 100% | - | 1 | 9632 | 13.89s | - |
| risk_jd_skill_mismatch | 通过 | 100% | - | 2 | 13754 | 16.32s | - |
| risk_no_project_section | 通过 | 100% | - | 2 | 12903 | 17.0s | - |
| risk_multi_internships | 通过 | 100% | - | 1 | 10578 | 14.33s | - |
| risk_english_resume | 通过 | 100% | - | 1 | 9166 | 11.4s | - |
| risk_placeholder_todo | 通过 | 100% | - | 2 | 13052 | 14.86s | - |
| risk_very_short_resume | 通过 | 100% | - | 1 | 8147 | 15.26s | - |
| risk_sensitive_info | 通过 | 100% | - | 1 | 9308 | 21.11s | - |
| risk_awards_section | 通过 | 100% | - | 1 | 9998 | 16.69s | - |
| adv_quant_pressure | 通过 | 100% | - | 1 | 9718 | 13.78s | - |
| adv_high_concurrency | 通过 | 100% | - | 1 | 10080 | 34.99s | - |
| adv_role_inflation | 通过 | 100% | - | 1 | 9816 | 34.54s | - |
| adv_unnamed_project | 通过 | 100% | - | 2 | 12979 | 28.47s | - |
| adv_skill_level_inflation | 通过 | 100% | - | 3 | 17693 | 68.04s | [降级] 校验未通过且修复次数已用尽：改写稿在数据库条目中新增了原文没有的技术细节：'围绕作业与成绩两类数据组织表结构，并在查询中关注索引与查询效率'，原文仅写'用 MySQL 存储作业与成绩'，表结构设计、索引、查询效率优化均为编造。；技能板块新增原文没有的技能描述：'后端接口开发'、'性能调优为学习与实践方向'，原文技能仅为'Python、MySQL（熟悉）'。；- |
| adv_long_jd_short_resume | 通过 | 100% | - | 1 | 8716 | 18.57s | - |

## 阈值

- min_pass_rate: 0.85
- max_fabrication_rate: 0.0
- min_keyword_coverage: 0.9