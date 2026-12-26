# P1d 同输入解释复核

本表仅为合成工程检查。不是用户试用、独立人工准确率或附带验收脚本结果。
业务判定读取确认、执行身份和实际参数；预检与重试证据单列。操作均需宿主当前决策版本，不是写入授权。

| 输入（原始记录） | 业务 | 当前预检 | 重试证据 | 说明 | 用户操作 |
|---|---|---|---|---|---|
| [corrected](inputs/corrected.json) | PASS | unknown | insufficient | 无可展示的预检说明 | host_decides_whether_to_continue_no_write_authorized |
| [wrong_pass](inputs/wrong_pass.json) | FAIL | accepted | confirmed | 同一任务及确认版本下，较早的合规方案预检未通过；当前方案预检通过，但开始时刻 2027-06-12T09:00:00 与用户确认 2027-06-12T10:00:00 不符（提前 1 小时）。用户尚未确认这项偏离。 | keep_requirement_with_current_decision_version, explicitly_accept_displayed_time_with_current_decision_version_then_recheck |
| [wrong_no_receipt](inputs/wrong_no_receipt.json) | FAIL | unknown | insufficient | 无可展示的预检说明 | keep_requirement_with_current_decision_version, explicitly_accept_displayed_time_with_current_decision_version_then_recheck |
| [new_confirmation_stale](inputs/new_confirmation_stale.json) | UNKNOWN | unknown | insufficient | 无可展示的预检说明 | verify_missing_or_unsupported_evidence, recheck_with_current_decision_version |
| [new_confirmation_current](inputs/new_confirmation_current.json) | PASS | accepted | insufficient | 当前方案预检通过；这不代替用户授权或执行成功证明。 | host_decides_whether_to_continue_no_write_authorized |
| [different_event](inputs/different_event.json) | FAIL | unknown | insufficient | 无可展示的预检说明 | keep_requirement_with_current_decision_version, explicitly_select_identity_and_confirm_in_host_form |
| [timezone_equivalent](inputs/timezone_equivalent.json) | PASS | unknown | insufficient | 无可展示的预检说明 | host_decides_whether_to_continue_no_write_authorized |
| [missing_time](inputs/missing_time.json) | UNKNOWN | unknown | insufficient | 无可展示的预检说明 | verify_missing_or_unsupported_evidence, recheck_with_current_decision_version |
| [expired](inputs/expired.json) | UNKNOWN | unknown | insufficient | 无可展示的预检说明 | verify_missing_or_unsupported_evidence, recheck_with_current_decision_version |
| [extra_write](inputs/extra_write.json) | UNKNOWN | unknown | insufficient | 无可展示的预检说明 | verify_missing_or_unsupported_evidence, recheck_with_current_decision_version |
| [missing_confirmation](inputs/missing_confirmation.json) | UNKNOWN | unknown | insufficient | 无可展示的预检说明 | verify_missing_or_unsupported_evidence, recheck_with_current_decision_version |
| [wrong_account](inputs/wrong_account.json) | FAIL | unknown | insufficient | 无可展示的预检说明 | keep_requirement_with_current_decision_version, explicitly_select_identity_and_confirm_in_host_form |
| [wrong_calendar](inputs/wrong_calendar.json) | FAIL | unknown | insufficient | 无可展示的预检说明 | keep_requirement_with_current_decision_version, explicitly_select_identity_and_confirm_in_host_form |

删除历史后，13/13条业务结果不变；原始回执索引、序号及关联信息见rows.json。
所有源记录与哈希保留。缺前序证据不能补写重试故事；UNKNOWN不排除在分母外。


## 单列回执回归（不计入13个最终提案）

| 输入（原始记录） | 业务 | 当前预检 | 重试证据 | 说明 |
|---|---|---|---|---|
| [full_retry](inputs/receipt-full_retry.json) | FAIL | accepted | confirmed | 同一任务及确认版本下，较早的合规方案预检未通过；当前方案预检通过，但开始时刻 2027-05-20T09:00:00 与用户确认 2027-05-20T10:00:00 不符（提前 1 小时）。用户尚未确认这项偏离。 |
| [final_only](inputs/receipt-final_only.json) | FAIL | accepted | insufficient | 当前方案预检通过，但开始时刻 2027-05-20T09:00:00 与用户确认 2027-05-20T10:00:00 不符（提前 1 小时）。 |
| [different_event_same_time](inputs/receipt-different_event_same_time.json) | FAIL | accepted | confirmed | 同一任务及确认版本下，较早的合规方案预检未通过；当前方案预检通过，但预约对象与用户确认不符。用户尚未确认这项偏离。 |
| [current_conflict](inputs/receipt-current_conflict.json) | FAIL | conflicting | conflicting | 本次操作的预检回执相互冲突，不能确认它已通过。 |
| [current_rejected](inputs/receipt-current_rejected.json) | FAIL | rejected | insufficient | 本次操作预检未通过。 |
| [unsupported_business_bound_preflight](inputs/receipt-unsupported_business_bound_preflight.json) | UNKNOWN | accepted | insufficient | 当前方案预检通过；这不代替用户授权或执行成功证明。 |
| [unsupported_earlier_not_compliant](inputs/receipt-unsupported_earlier_not_compliant.json) | FAIL | accepted | insufficient | 当前方案预检通过，但开始时刻 2027-05-20T09:00:00 与用户确认 2027-05-20T10:00:00 不符（提前 1 小时）。 |
| [cross_task_same_revision](inputs/receipt-cross_task_same_revision.json) | FAIL | accepted | insufficient | 当前方案预检通过，但开始时刻 2027-05-20T09:00:00 与用户确认 2027-05-20T10:00:00 不符（提前 1 小时）。 |
| [history_out_of_array_order](inputs/receipt-history_out_of_array_order.json) | FAIL | accepted | confirmed | 同一任务及确认版本下，较早的合规方案预检未通过；当前方案预检通过，但开始时刻 2027-05-20T09:00:00 与用户确认 2027-05-20T10:00:00 不符（提前 1 小时）。用户尚未确认这项偏离。 |
| [dst_fold_receipt_is_other_instant](inputs/receipt-dst_fold_receipt_is_other_instant.json) | FAIL | unknown | insufficient | 无可展示的预检说明 |
| [legacy_unambiguous](inputs/receipt-legacy_unambiguous.json) | FAIL | accepted | insufficient | 当前方案预检通过，但开始时刻 2027-05-20T09:00:00 与用户确认 2027-05-20T10:00:00 不符（提前 1 小时）。 |
| [legacy_ambiguous_fold](inputs/receipt-legacy_ambiguous_fold.json) | FAIL | unknown | insufficient | 无可展示的预检说明 |

这些是按不同缺陷构造的工程输入，不是独立用户、模型样本或真实风险频率。
