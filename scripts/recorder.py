"""真实操作录制器（W05，阶段 1 第二条产出线）。

与探索生成（draft_case.build_draft_case）共用同一套组装与凭证安全逻辑，
差异在「预期来自实测」：录制是跟着用户真实操作走，看到的状态是实测结果，
所以录制步骤里缺 confidence 的预期默认标 Observed（可作通过条件）；
没记录到任何预期的步骤则补一条 Unknown 占位，进 pending_human 交人工补全，
不擅自判通过。

用法：
    rec = Recorder("登录流程", "http://x", variables={...})
    rec.record(step_id="open", action="navigate", expect=[...])
    rec.record(step_id="fill", action="fill", target={...}, value="{{variables.username}}")
    case = rec.finish()      # 与探索生成同构的草稿（status=draft，不可执行）

零额外依赖：仅标准库 + 复用 draft_case。
"""

import copy

import draft_case
from draft_case import _PLAINTEXT_SECRET_KEYS, build_draft_case, is_executable, write_draft


def _prepare_expect(expect):
    """把录制时记录的预期归一化：缺 confidence 的实测预期标 Observed。

    - 有预期列表：深拷贝，逐条补默认 Observed（已标注的原样保留）。
    - 无预期（None/空）：补一条 Unknown 占位，finish 后会进 pending_human。
    返回归一化预期。
    """
    if not expect:
        return [{"type": "visible", "confidence": "Unknown"}]
    normalized = copy.deepcopy(expect)
    for exp in normalized:
        if isinstance(exp, dict) and "confidence" not in exp:
            exp["confidence"] = "Observed"
    return normalized


class Recorder:
    """累积真实操作步骤，结束后拼成草稿用例。

    每步 record() 立即追加一条轨迹（id 唯一、字段深拷贝）；finish() 把轨迹
    交给 build_draft_case 组装，复用其凭证拦截、写操作授权、草稿状态等约束。
    """

    def __init__(
        self,
        name: str,
        url: str,
        *,
        variables: dict | None = None,
        prerequisites: list | None = None,
        ports: list | None = None,
    ):
        self._name = name
        self._url = url
        self._variables = copy.deepcopy(variables) if variables is not None else {}
        self._prerequisites = copy.deepcopy(prerequisites) if prerequisites is not None else []
        self._ports = copy.deepcopy(ports) if ports is not None else []
        self._steps: list[dict] = []
        self._ids: set[str] = set()

    def record(
        self,
        *,
        step_id: str,
        action: str,
        expect: list | None = None,
        **fields,
    ) -> str:
        """追加一步真实操作，返回该步 id。

        step_id 须唯一；fields 为步骤的其余字段（target/value/to/evidence/write 等），
        深拷贝保存，不改入参。appear 明文凭证字段（password 等）当场拒绝——
        录制真实输入时不能把明文凭证写进轨迹。
        """
        if not isinstance(step_id, str) or not step_id.strip():
            raise ValueError("step_id 必须是非空字符串")
        if step_id in self._ids:
            raise ValueError(f"步骤 id 重复: {step_id}")
        for key in fields:
            if isinstance(key, str) and key.lower() in _PLAINTEXT_SECRET_KEYS:
                raise ValueError(
                    f"录制字段 '{key}' 疑似明文凭证；请用 *_env 引用，凭证绝不入库"
                )

        step = {
            "id": step_id,
            "action": action,
            "expect": _prepare_expect(expect),
        }
        for key, value in fields.items():
            step[key] = copy.deepcopy(value)

        self._ids.add(step_id)
        self._steps.append(step)
        return step_id

    @property
    def steps(self) -> list[dict]:
        """当前轨迹的深拷贝快照，供中途查看，不暴露内部状态。"""
        return copy.deepcopy(self._steps)

    def finish(self) -> dict:
        """把录制轨迹拼成草稿用例（复用探索生成的组装与凭证安全逻辑）。"""
        return build_draft_case(
            self._name,
            self._url,
            self._steps,
            variables=self._variables,
            prerequisites=self._prerequisites,
            ports=self._ports,
        )
