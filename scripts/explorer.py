"""阶段 1 探索线轨迹记录器（Explorer）。

与 recorder.py（录制线）对称，是探索生成路径此前缺失的配套工具：
- 录制线：跟着用户真实操作走，看到的是实测结果 -> 缺 confidence 默认 Observed。
- 探索线：WorkBuddy 用受控浏览器自主探索，拿不准的是观察 -> 缺 confidence 默认 Unknown，
  不可直接判通过，组装时进 pending_human 交门禁①人工补全。

两条线共用 draft_case.build_draft_case 的组装、凭证安全、写操作授权与草稿约束，
差异只在「缺 confidence 时的默认值」。零额外依赖：标准库 + 复用 draft_case。

用法：
    exp = Explorer("WordPal 教材库浏览", "https://www.wordpal.cloud", variables={...})
    exp.observe(step_id="open", action="navigate", expect=[{"type": "url"}])
    exp.observe(step_id="detail", action="click", target={...})   # 无预期 -> Unknown 占位
    case = exp.finish()      # 与录制/探索同构的草稿（status=draft，不可执行）
"""

import copy

from draft_case import _PLAINTEXT_SECRET_KEYS, build_draft_case, is_executable


def _prepare_expect(expect):
    """把探索时记录的预期归一化：缺 confidence 的标 Unknown（探索拿不准）。

    - 有预期列表：深拷贝，逐条补默认 Unknown（已标注的原样保留，含非法值交 schema 拒绝）。
    - 无预期（None/空）：补一条 Unknown 占位，finish 后进 pending_human。
    """
    if not expect:
        return [{"type": "visible", "confidence": "Unknown"}]
    normalized = copy.deepcopy(expect)
    for exp in normalized:
        if isinstance(exp, dict) and "confidence" not in exp:
            exp["confidence"] = "Unknown"
    return normalized


class Explorer:
    """累积浏览器探索观察，结束后拼成草稿用例。

    每步 observe() 立即追加一条轨迹（id 唯一、字段深拷贝）；finish() 把轨迹交给
    build_draft_case 组装，复用其凭证拦截、写操作授权、草稿状态等全部约束。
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

    def observe(
        self,
        *,
        step_id: str,
        action: str,
        expect: list | None = None,
        **fields,
    ) -> str:
        """追加一步探索观察，返回该步 id。

        step_id 须唯一；fields 为其余字段（target/value/to/evidence/write 等），
        深拷贝保存，不改入参。明文凭证字段（password 等）当场拒绝——
        探索时也不能把明文凭证写进轨迹。
        """
        if not isinstance(step_id, str) or not step_id.strip():
            raise ValueError("step_id 必须是非空字符串")
        if step_id in self._ids:
            raise ValueError(f"步骤 id 重复: {step_id}")
        for key in fields:
            if isinstance(key, str) and key.lower() in _PLAINTEXT_SECRET_KEYS:
                raise ValueError(
                    f"字段 '{key}' 疑似明文凭证；请用 *_env 引用，凭证绝不入库"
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

    # 与 recorder.record 对齐的别名，便于两条线代码互换
    record = observe

    @property
    def steps(self) -> list[dict]:
        """当前轨迹的深拷贝快照，供中途查看，不暴露内部状态。"""
        return copy.deepcopy(self._steps)

    def finish(self) -> dict:
        """把探索轨迹拼成草稿（复用探索/录制共用的组装与凭证安全逻辑）。"""
        return build_draft_case(
            self._name,
            self._url,
            self._steps,
            variables=self._variables,
            prerequisites=self._prerequisites,
            ports=self._ports,
        )
