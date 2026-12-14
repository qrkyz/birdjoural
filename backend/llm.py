"""
鉴别特征说明模块：回答「为什么是这只鸟、和相似种怎么区分」。
这是强化「AI 不可替代」的第二道保险——固定规则写不出针对具体鸟的鉴别说明。

  模型决定 -> 鉴别说明文字（结合鸟种特征 + 该用户的历史易错记录）
  代码决定 -> 本地模板兜底、失败回退、内容拼接与长度截断
  人决定   -> 是否采纳、是否手动改写备注

默认本地模板兜底（断网也能演示）；配置 LLM_API_KEY 后走大模型生成。
"""
import os

from database import get_db


def _local_template(species_row, history_text):
    """本地兜底：把鸟种库里的鉴别要点组织成说明，断网可用。"""
    name = species_row["name_cn"]
    latin = species_row["name_latin"] or ""
    family = species_row["family"] or ""
    desc = species_row["description"] or "暂无该鸟种的特征描述。"
    text = f"【{name}】{family} · {latin}\n鉴别要点：{desc}"
    if history_text:
        text += f"\n结合你的记录：{history_text}"
    return text


def _call_llm(species_row, history_text):
    """【待填】配置 key 后调用大模型生成个性化鉴别说明。"""
    import requests

    api = os.environ.get("LLM_API_BASE", "")
    key = os.environ.get("LLM_API_KEY", "")
    if not api or not key:
        raise RuntimeError("未配置 LLM_API_BASE / LLM_API_KEY")
    prompt = (
        "你是观鸟导师。根据鸟种特征和用户历史记录，"
        "用两三句话说明为什么是这只鸟、如何与相似种区分。\n"
        f"鸟种：{species_row['name_cn']}（{species_row['family']}）\n"
        f"特征：{species_row['description']}\n"
        f"用户历史：{history_text or '无'}"
    )
    # TODO: 按所选大模型服务的文档构造请求（OpenAI 兼容格式示例）
    resp = requests.post(
        api,
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": os.environ.get("LLM_MODEL", "gpt-4o-mini"),
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 300,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def explain(species_id, history_text=""):
    """生成鉴别说明；大模型失败一律回退本地模板，保证主流程不中断。"""
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM species WHERE id = ?", (species_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return "未找到该鸟种信息。"

    if os.environ.get("LLM_API_KEY") and os.environ.get("LLM_API_BASE"):
        try:
            return _call_llm(row, history_text)
        except Exception:
            pass  # 静默回退，断网/超限都不影响演示
    return _local_template(row, history_text)


def history_hint(species_id):
    """把该鸟种的历史易错情况压成一句话，喂给说明生成（个性化诊断）。"""
    conn = get_db()
    try:
        total = conn.execute(
            "SELECT COUNT(*) FROM observations WHERE species_id = ?", (species_id,)
        ).fetchone()[0]
        unconfirmed = conn.execute(
            "SELECT COUNT(*) FROM observations WHERE species_id = ? AND confirmed_by_human = 0",
            (species_id,),
        ).fetchone()[0]
    finally:
        conn.close()
    if total == 0:
        return ""
    return f"你此前记录过这个鸟种 {total} 次，其中 {unconfirmed} 次未经人工确认，建议重点核对特征。"
