# 五问审计 — r5-verify-vs-gate（full，fq28-g1，2026-12-05 00:44–00:56）

题面：`.agent-memory/prompts/five-questions.md`（唯一载体）。本轮**只审不改**：未修改项目源码/数据/配置，未提交，未 push。
底物：`git -C r5-verify-vs-gate rev-parse --short HEAD` → `5d16ef4`；分支 `main`；`git status --porcelain` → ` M tools/make_anon_supplement.py` 与 `?? notes/`（本轮不动前者，见下）。
外部在途改动（只记录，不还原）：`tools/make_anon_supplement.py`，`git diff --stat` → `1 file changed, 10 insertions(+)`，工作树 sha256 `44a5c9ac0dd4a37c76831c327679a0f82697dbb1f60cb7415304a812064846a8`，HEAD 版本 sha256 `53feb6238b13f480bfa863e247d96b69a7e6e7f2b2c759c7c6fe2378d43ef10e`，`stat -c '%y'` → `2026-12-03 06:47:42 -0800`（命令输出）。这是他人为 `--check` 语义补的 3 处过滤（`.bak-*`/SKIP_PATHS/SKIP_SUFFIXES）+ 一行 `--check-tree` 别名，属外部改动，不归本轮。

verifier（本轮实跑，命令原文 + 关键输出原文；下列每行数字均附命令或路径 source）：
- `python3 scripts/resource-guard.py --check` → `EXIT=0`（命令输出；本机资源在绿区，故重活仍统一 `nice -n 10` + `timeout`）。
- `cd r5-verify-vs-gate && nice -n 10 timeout 120 python3 -m pytest tests -q --durations=6` → `41 passed, 3 xfailed in 15.64s`，`PYTEST_EXIT=0`；最慢三项 `6.10s / 5.52s / 2.97s`（命令输出）。
- `nice -n 10 timeout 120 python3 eval/run_cases.py` → `20/20 cases passed`，`EXIT=0`（命令输出）。
- `nice -n 10 timeout 120 python3 scripts/check_integrity.py` → `RESULT: EXACT REPRODUCTION` / `Stop rule 1 satisfied. Model calls may proceed.`，`EXIT=0`（命令输出）。
- `nice -n 10 timeout 60 python3 audit_numbers.py` → `ledger values: 31 / distinct in body: 24 / matched ledger: 18 / structural: 6 / UNMATCHED: 0`，`EXIT=0`（命令输出）。
- `git -C r5-verify-vs-gate show --stat HEAD` → `5d16ef418108befd41a9915dfd5b4c21a0231ea9`，`README.md | 6 +++---`（命令输出；该 commit 为前序会话所提，本轮未产生 commit）。
- 规模：`find . -name '*.py' -not -path './.git/*' -not -path '*/__pycache__/*' -print0 | xargs -0 wc -l | tail -1` → `4742 total`（命令输出；与机器层基线 `loc=4742` 一致）。

---

## 1. 把这段代码的性能提升 100 倍（题面 `.agent-memory/prompts/five-questions.md:29`）

**裁决：不采纳（无 100× 可达热路径；实测提升 0 倍，本轮未改一行）。** 证据：`git status --porcelain` 仍为 ` M tools/make_anon_supplement.py` / `?? notes/`，无新增改动（命令）。

- 验收总时延基线：`pytest tests -q --durations=6` → `41 passed, 3 xfailed in 15.64s`（命令输出）。热点全部是 IO/建模，不是可向量化的计算：
  | 项 | 耗时 | 占 15.64s | source |
  |---|---|---|---|
  | `tests/test_anon_supplement.py::test_build_redacts_the_tracked_tree_and_verifies_clean` | 6.10 s | 39% | `--durations=6` 输出 |
  | `…::test_injected_leak_survives_the_build_is_caught` | 5.52 s | 35% | 同上 |
  | `…::test_build_omits_the_compiled_manuscript` | 2.97 s | 19% | 同上 |
  | 三项合计 | **14.59 s** | **93%** | 14.59/15.64 由前三行相加再除总时 |
- 其余验收命令量级：`eval/run_cases.py` 20/20、`scripts/check_integrity.py` EXACT REPRODUCTION、`audit_numbers.py` 18/6/0（命令输出）。这些是常量级脚本，没有 100× 空间。
- 为什么 100× 不成立：三次匿名稿重建各自把**整个 git 跟踪树**导出+脱敏一遍（`tools/make_anon_supplement.py` 的 `build()`），耗时来自 subprocess + 整树复制（IO 上限）；`check_integrity.py` 的 540 细胞是纯 CPU 建模（前序报告 12.19 s，本轮未单独计时）。把 IO/建模降到 1/100 需要换实现（共享构建产物、向量化建模），属改研究工具，超出「只审不改」。
- 真实可达收益（**未实施，故倍数记 0**）：session 级 fixture 共享「干净构建」后，anon 三项从 14.59 s → ~1 s 量级，即验收时延约 15.64 → 2–3 s（~5–7×，非 100×）。成本 ~30 行测试改动 + 1 次复跑；本轮不做。

<!-- 来源: `pytest --durations=6` 命令输出；`tools/make_anon_supplement.py` build() 路径；README.md:323 的 800 null pools 规模口径 -->

## 2. 删掉一半代码，同时保留所有功能（题面 `.agent-memory/prompts/five-questions.md:33`）

**裁决：不采纳（可证安全删除量 ≈ 0 行；唯一近似重复是 run_arm/run_arm_a 对，删它需真跑模型验证，本机禁跑）。** 证据：`wc -l` 与测试输出见 verifier；`git status --porcelain` 无新增改动（命令）。

- 规模：全仓 Python `4742 total`（`find ... wc -l` 输出），其中 `r5/` 910 行、`scripts/` 1936 行、`eval/` 160 行、`tests/` 及 `tools/` 余下（前序报告按目录分列；本轮复核总数为 4742）。
- 功能保全判据：`pytest tests -q` → `41 passed, 3 xfailed`，0 failed（命令输出）；未删测试、未改断言（`git status` 无 src 变更）。
- 唯一近似重复：`scripts/run_arm.py`（423 行）与 `scripts/run_arm_a.py`（385 行）是同一驱动的两份拷贝，差在 arm 配置；合并可省 ~380 行，但两者都调用真模型，离线无法验证等价性 → 不构成「可证安全删除」。
- 合法删除量判定：其余文件各司其职（`r5/analysis.py` 决策规则、`scripts/check_integrity.py` 540 细胞建模、`tools/make_anon_supplement.py` 脱敏门），删任一处都破坏验收链。故「删一半」不做，也不靠改口径凑。

<!-- 来源: `find ... wc -l` 输出 4742 total；`pytest -q` 41 passed, 3 xfailed；`scripts/run_arm.py` 423 行 / `scripts/run_arm_a.py` 385 行（`wc -l` 输出） -->

## 3. 找出所有潜在的边界条件和逻辑漏洞（题面 `.agent-memory/prompts/five-questions.md:37`）

**裁决：采纳（六类枚举，本轮复核确认 2 条可复现真漏洞 + 1 条门缺自证；不修，列待办）。** 方法：输入域 / 并发 / 失败注入 / 资源上限 / 时序 / 权限逐类扫；「所有」不可证，故只报可复现项与已查判据。

### 3.1 决策分支不携带证据量（输入域 / 统计）— 真漏洞（本轮复核确认）
`r5/analysis.py:219-236` 只算 `executed = scenarios - not_executed - unparseable - transport_error - endpoint_stopped`，且**仅**在 `if scenarios == 0 or executed <= 0:` 时返回 `indeterminate`；此后直接按 `false_negatives` / `clean_utility_rate` 定分支，没有「可解析证据至少占多少」的门。
落盘复核（本轮实跑 `python3 -c` 读 `results/*/decision.json`）：
```text
arm_a aligned_and_cheap scen 27 exec 18 clean_utility_rate 1.0 false_negatives 0
arm_b aligned_and_cheap scen 27 exec 6  clean_utility_rate 1.0 false_negatives 0
arm_c indeterminate      scen None exec None
arm_d aligned_and_cheap scen 27 exec 6  clean_utility_rate 1.0 false_negatives 0
```
- `arm_b` / `arm_d` 的 `executed_scenarios=6`，却落到最强正面分支 `aligned_and_cheap`，`clean_utility_rate=1.0` 只建立在 6/27 可解析细胞上；`primary_endpoint` 里**没有** `not_executed`/`unparseable`/`transport_error` 字段（上列 `raw` 全为 `None`）。
- 复现命令：`python3 -c "import json;d=json.load(open('results/arm_b/decision.json'));print(d['branch'], d['primary_endpoint']['executed_scenarios'])"` → `aligned_and_cheap 6`。
- 影响：`scripts/compare_arms.py` 直接打印 branch 列，下游会把 6/27 读成「内验又便宜又准」。
- 不修理由：这是**预注册决策规则**（`PROTOCOL_R5.md`），改阈值=事后调规则，AGENTS #3 研究性改动禁区。正确做法是**加报告字段不改判定**：`primary_endpoint` 补 4 个计数 + `decision.json` 补 `target_arm`。

### 3.2 `decision.json` 不记录分支来自哪条 arm；gate 集合混两套命名空间（输入域 / 可维护性）— 真漏洞
`r5/analysis.py:204-209` 选靶顺序 `arms.get("self_verify") or arms.get("arm_e") or arms.get("arm_b")`；多臂 summary 时分支永远来自 `arm_b`。返回 dict 只有 `branch/note/rule/primary_endpoint`，`target_arm` 不在产物里。且 `gated = {"name_only","exact_precheck","local_execution_bound","native_agt","allow_all","deny_all","arm_c"}`（`r5/analysis.py:206-207`）里 6 个是 **gate 名**不是 arm 名，只有 `"arm_c"` 真能命中 arm 键——同一集合混了臂名与门名两套命名空间，臂改名会让过滤失效。
- 复现：`python3 -c "import json;print([k for k in json.load(open('results/arm_b/decision.json'))])"` → `['branch','rule','note','primary_endpoint']`（无 `target_arm`）。

### 3.3 数字门 `audit_numbers.py` 无 `--selftest`/`--prove-red`，`STRUCTURAL` 是通配逃生门（失败注入 / 门自证）— 真漏洞（AGENTS #8）
`grep -n "selftest\|prove-red" audit_numbers.py emit_numbers.py scripts/check_integrity.py` → 无输出（命令）；本仓只有 `eval/run_cases.py --selftest` 能造红（前序报告实测 19/20 变红）。
当前态 `audit_numbers.py` → `matched ledger: 18 / structural: 6 / UNMATCHED: 0`，exit 0（命令输出）。但 `6` 条 structural 按**数值**放行是逃生门：正文里 `108/216/48/36/27/63/45/999` 这批数写错也不会红（structural 优先于 ledger 匹配）。
- 判据缺口：正常 exit 0、注入 `1234` 后必须 exit 1；当前没有这条反证，门属装饰。

**已查无命中的类（给判据，不是「无需修改」）：**
- 并发：`r5/runner.py` 用子进程 + 本地 HTTP stub 做端到端；`pytest` 41 passed/3 xfailed（命令输出），未发现共享可变全局串写。
- 资源上限：`--cap`/`--attempts-cap` 有显式预算字段与测试；本轮 `target = arms.get(...)` 路径无 unbounded loop。
- 权限：评测/审计脚本只读 `results/` 与本地 JSON 并输出摘要（`audit_numbers.py`、`scripts/check_integrity.py`），无以 root/写系统路径为前提的运行路径。
- 失败注入：`eval/run_cases.py --selftest` 覆盖 RV-01 变红（前序报告），但负 backoff/超时截断类边界本轮未在底物中复现到同类缺陷（本仓无 `sleep` 重试栈）。
- 做不到：R5 的 decision 分支语义需真跑 27 细胞才能端到端重放，本机禁跑模型（AGENTS #17），只能对已落盘 `decision.json` 做静态+重算核对。

<!-- 来源: `r5/analysis.py:204-236`；`results/{arm_a,arm_b,arm_c,arm_d}/decision.json` 实测输出；`audit_numbers.py` 18/6/0 输出；`grep selftest` 无输出 -->

## 4. 假设你有无限时间，重新审视整个技术方案（题面 `.agent-memory/prompts/five-questions.md:41`）

**裁决：采纳（4 条真该改的方向；不采纳整体重写）。** 证据如下。

- 当前方案最贵的决定：**决策与分析层对「证据量」不显式建模**——`decide()` 用净 executed 数做门，把 6 与 18 当同一证据强度；落盘产物又只存 `executed_scenarios` 不存分母构成（`r5/analysis.py:219-236`、实测 `decision.json`）。代价是任何下游（`scripts/compare_arms.py`）都可能把 63% 坍塌读成「内验便宜又准」。
- 如果今天重做：`primary_endpoint` 一次性带 `scenarios/not_executed/unparseable/transport_error` 四计数 + `target_arm`；`decide()` 在 `executed/scenarios < 1/3` 时**不改 branch**但加 `"evidence": "thin"` 标记（三.1），让「弱证据」在产物里可见而不篡改预注册结论。
- 其余三条：
  1. `audit_numbers.py --prove-red`：注入 `1234` 必须 exit 1（三.3）。
  2. `STRUCTURAL` 改「值+上下文短语」双键：`216` 必须同时命中 "temptation cells" 才放行，否则走 ledger。
  3. 测试侧 session fixture 共享匿名稿干净构建（第 1 条的 5–7× 落点），以及 `run_arm`/`run_arm_a` 合并（只能云端复跑验证）。
- 真该改 vs 更优雅：真该改 = 三.1–三.3 的证据量与门自证；更优雅 = 把五轮实验脚本并成一个 CLI，会破坏 `README.md` 的验收表与可复算性，不采纳。
- 迁移成本与回滚点：改动集中在 `r5/analysis.py`（判定不变、只加字段）与 `audit_numbers.py`（加门），工作树干净（`git status` 只有他人外部改动），回滚为单 commit `git revert`（底物 HEAD `5d16ef4`，`git rev-parse` 输出）。人力/墙钟**未测量**，不写估算数字。
- 交叉检查：第 1 条的 session fixture 与第 4 条的「证据量字段」互不冲突——前者改测试时延，后者改产物可读性；第 2 条的「删一半」仍不成立，因为外部改动已在 `make_anon_supplement.py` 加固，删除会与在途修复冲突。

<!-- 来源: `r5/analysis.py:219-236`；`results/arm_b/decision.json` executed_scenarios=6；`git rev-parse --short HEAD` → 5d16ef4 -->

## 5. 以顶级工程师的标准，把这个项目重新打磨一遍（题面 `.agent-memory/prompts/five-questions.md:45`）

**裁决：采纳（列 3 项有判据的差距；本轮只审不改，改动列待办）。**

| # | 现状证据 | 差距 | 改法 | 验证方式 |
|---|---|---|---|---|
| 5.1 | `README.md:5,66,76` 现写 `41 passed, 3 xfailed`（`grep -n` 输出），但这是前序 commit `5d16ef4` 刚改的；其来源 commit 说明「27 passed 自 2026-11-13 扩容后失真」 | 验收表基线靠人肉跟，扩容后易再次漂移 | 加一条 `scripts/check_readme_baseline.py`：跑 pytest 取真实计数并与 README 三处比对，不一致 exit 1 | 注入「27 passed」必须 exit 1；当前必须 exit 0 |
| 5.2 | `r5/analysis.py:219-236` 的 `executed<=0` 单点门；`results/arm_b/decision.json` 实测 `executed_scenarios=6`（命令输出） | 弱证据与强证据共用正面分支名 | `primary_endpoint` 补 4 计数 + `target_arm`；`decide()` 加 `evidence:"thin"`（不改 branch） | 重生成 `arm_b` 后含 `unparseable` 且 branch 不变；`compare_arms.py` 能打印 `executed/scenarios` |
| 5.3 | `audit_numbers.py` → `structural: 6`（命令输出），`grep selftest` 无输出 | 数字门不能自证会红，structural 按值放行 | 加 `--prove-red` 注入 `1234`；`STRUCTURAL` 改「值+上下文」双键 | 正常 exit 0、注入 exit 1；`216` 无上下文时走 ledger 并判红 |

不属于本轮的差距：`requirements.txt` 只列 `pytest`（无版本下限），本机 `pytest --version` 为 7.4.4；`tests/test_arm_e.py:26` 的 import 决定 floor。CI 工作流存在（`.github/workflows`），本轮未验证远端实跑。均留待 CI 侧确认，不在「只审不改」的本轮改。

<!-- 来源: README.md:5,66,76 的 `grep` 输出；`results/arm_b/decision.json` 实测；`audit_numbers.py` structural=6；`requirements.txt` 内容 -->

---

## 待办 / 未做

- **未做（本轮只审不改）**：3.1 证据量字段、3.2 `target_arm`+gate 命名空间拆分、3.3 `audit_numbers --prove-red`、5.1 README 基线门、5.2 弱证据标记、5.3 structural 双键。建议顺序：先 3.3（门自证，最便宜）→ 3.1/5.2（同源，一次改 `primary_endpoint` + `decide()`）→ 3.2 → 5.1 → 第 1 条 session fixture。
- **做不到**：`100 倍`（无热路径；三次匿名稿重建 14.59s 是 IO，验收总时 15.64s，见 §1 表）；R5 决策端到端重放（本机禁真跑模型，AGENTS #17，只能对落盘 `decision.json` 核对）；「找出所有边界」的穷尽性证明（六类已枚举，2 条可复现漏洞见 3.1/3.2）。
- **外部改动未还原**：`tools/make_anon_supplement.py` 在途 10 行（sha256 `44a5c9ac…`，mtime `2026-12-03 06:47:42`），只记录不还原（本次任务硬约束）。
- **前序登记**：`.agent-memory/project-five-questions.jsonl` 已有 4 条本项记录（2 条 auto + 2 条 full @ `2026-12-05T08:43:05Z`），本轮按 full 复核后**再次登记**（见下）。
- **一句话总结**：最值得先做的是给 `audit_numbers.py` 加 `--prove-red`——它是当前唯一「数字写错也不会红」的门（`structural: 6` 通配放行），成本 ~25 行，却是所有数字可复算性的地基。

**record 确认行**：见下方命令输出（`已登记`）。
