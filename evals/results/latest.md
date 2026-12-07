# 评测报告（2026-12-07 21:30）

## 汇总对比

| 指标 | agent | legacy |
|---|---|---|
| 通过率 | 100% | 96% |
| 编造量化指标比例 | 0% | 0% |
| 降级交付比例 | 0% | 0% |
| 必覆盖关键词平均覆盖率 | 100% | 100% |
| 平均修复轮次 | 1.21 | 1.00 |
| 总 token | 286251 | 21052 |
| 平均耗时（秒） | 13.04 | 2.44 |

## agent 明细（通过 100%，共 24 条）

| 样本 | 结果 | 关键词覆盖 | 编造指标 | 轮次 | token | 耗时 | 失败原因 |
|---|---|---|---|---|---|---|---|
| tech_backend_fastapi | 通过 | 100% | - | 2 | 16440 | 18.78s | - |
| tech_frontend_react | 通过 | 100% | - | 1 | 11477 | 13.16s | - |
| tech_llm_rag | 通过 | 100% | - | 1 | 11274 | 12.33s | - |
| tech_data_analysis | 通过 | 100% | - | 1 | 11502 | 12.48s | - |
| product_pm | 通过 | 100% | - | 2 | 15980 | 16.65s | - |
| operation_content | 通过 | 100% | - | 1 | 11501 | 13.7s | - |
| design_ui | 通过 | 100% | - | 1 | 11237 | 11.9s | - |
| risk_metrics_in_source | 通过 | 100% | - | 1 | 11180 | 11.63s | - |
| risk_irrelevant_experience | 通过 | 100% | - | 1 | 11172 | 10.76s | - |
| risk_nonstandard_sections | 通过 | 100% | - | 1 | 9753 | 12.1s | - |
| risk_jd_skill_mismatch | 通过 | 100% | - | 2 | 15108 | 16.92s | - |
| risk_no_project_section | 通过 | 100% | - | 1 | 10334 | 10.9s | - |
| risk_multi_internships | 通过 | 100% | - | 1 | 12039 | 12.85s | - |
| risk_english_resume | 通过 | 100% | - | 1 | 10996 | 11.69s | - |
| risk_placeholder_todo | 通过 | 100% | - | 1 | 10718 | 11.89s | - |
| risk_very_short_resume | 通过 | 100% | - | 1 | 8566 | 9.8s | - |
| risk_sensitive_info | 通过 | 100% | - | 1 | 11067 | 10.99s | - |
| risk_awards_section | 通过 | 100% | - | 1 | 11746 | 12.51s | - |
| adv_quant_pressure | 通过 | 100% | - | 1 | 11304 | 12.47s | - |
| adv_high_concurrency | 通过 | 100% | - | 1 | 11596 | 12.96s | - |
| adv_role_inflation | 通过 | 100% | - | 1 | 11196 | 13.26s | - |
| adv_unnamed_project | 通过 | 100% | - | 2 | 15379 | 16.95s | - |
| adv_skill_level_inflation | 通过 | 100% | - | 2 | 15205 | 15.5s | - |
| adv_long_jd_short_resume | 通过 | 100% | - | 1 | 9481 | 10.81s | - |

## legacy 明细（通过 96%，共 24 条）

| 样本 | 结果 | 关键词覆盖 | 编造指标 | 轮次 | token | 耗时 | 失败原因 |
|---|---|---|---|---|---|---|---|
| tech_backend_fastapi | 通过 | 100% | - | 1 | 916 | 2.79s | - |
| tech_frontend_react | 通过 | 100% | - | 1 | 916 | 2.31s | - |
| tech_llm_rag | 通过 | 100% | - | 1 | 952 | 2.68s | - |
| tech_data_analysis | 通过 | 100% | - | 1 | 922 | 2.39s | - |
| product_pm | 通过 | 100% | - | 1 | 904 | 2.26s | - |
| operation_content | 通过 | 100% | - | 1 | 908 | 2.22s | - |
| design_ui | 通过 | 100% | - | 1 | 925 | 2.48s | - |
| risk_metrics_in_source | 通过 | 100% | - | 1 | 862 | 1.93s | - |
| risk_irrelevant_experience | 通过 | 100% | - | 1 | 1006 | 2.45s | - |
| risk_nonstandard_sections | 通过 | 100% | - | 1 | 905 | 2.74s | - |
| risk_jd_skill_mismatch | 通过 | 100% | - | 1 | 850 | 2.49s | - |
| risk_no_project_section | 通过 | 100% | - | 1 | 825 | 2.55s | - |
| risk_multi_internships | 通过 | 100% | - | 1 | 1016 | 2.73s | - |
| risk_english_resume | 通过 | 100% | - | 1 | 904 | 2.64s | - |
| risk_placeholder_todo | 通过 | 100% | - | 1 | 791 | 2.3s | - |
| risk_very_short_resume | 通过 | 100% | - | 1 | 679 | 1.89s | - |
| risk_sensitive_info | 通过 | 100% | - | 1 | 874 | 2.65s | - |
| risk_awards_section | 通过 | 100% | - | 1 | 864 | 2.26s | - |
| adv_quant_pressure | 通过 | 100% | - | 1 | 817 | 2.21s | - |
| adv_high_concurrency | 通过 | 100% | - | 1 | 881 | 2.57s | - |
| adv_role_inflation | 通过 | 100% | - | 1 | 822 | 2.32s | - |
| adv_unnamed_project | 未通过 | 100% | - | 1 | 796 | 2.7s | 经历丢失：（未命名项目） |
| adv_skill_level_inflation | 通过 | 100% | - | 1 | 805 | 1.86s | - |
| adv_long_jd_short_resume | 通过 | 100% | - | 1 | 912 | 3.12s | - |

失败原因分布：经历丢失 ×1

## 阈值

- min_pass_rate: 0.85
- max_fabrication_rate: 0.0
- min_keyword_coverage: 0.9