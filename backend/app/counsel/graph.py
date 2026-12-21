"""Deterministic counsel model. Persist only completed graph steps between requests."""
import re
from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from .schemas import PersonaId, TurnHint


class Exchange(TypedDict):
    text: str
    deltas: list[str]
    hints: NotRequired[list[dict[str, str]]]


class State(TypedDict):
    persona: PersonaId
    summary: str | None
    history: list[Exchange]
    text: str
    deltas: list[str]
    hints: list[TurnHint]


def suggest(state: State) -> dict:
    # Only send catalog keywords to discovery, never quotes from the session.
    current = state["text"]
    if not re.search(r"추천|찾아|알려|어디|어떤|뭐|뭘|어떨까|어때|고민|골라|좋을까", current):
        return {"hints": []}
    if re.search(r"추천\s*(?:말고|하지|필요\s*없|싫)|추천은?\s*괜찮", current):
        return {"hints": []}

    previous = state["history"][-1]["text"] if state["history"] else ""
    context = " ".join((state.get("summary") or "", previous, current))
    hints = []
    if "성수" in context and re.search(r"디저트|카페|케이크|만날 장소|데이트 코스", current):
        hints.append(TurnHint(kind="place", keyword="성수동 디저트"))
    if re.search(r"화해|사과|다퉜|싸웠", context) and re.search(r"꽃|선물", current):
        hints.append(TurnHint(kind="gift", keyword="화해 꽃다발"))
    return {"hints": hints}


def clarify(state: State) -> dict:
    if state["persona"] == "luv-and-not":
        return {"deltas": [
            "마음이 복잡했겠어요. 천천히 이야기해도 괜찮아요.",
            "\n\n상대가 마지막으로 한 말이나 행동은 무엇이었나요?",
        ]}
    question = {
        "mongle": "그때 마음이 어땠는지 더 들려주실래요?",
        "ppiyagi": "상대가 마지막으로 한 말이나 행동은 무엇이었나요?",
    }
    return {"deltas": ["조금 더 알아보고 싶어요. ", question[state["persona"]]]}


def recommendation(messages: list[str], *, planned_time: bool = False) -> str:
    # A short follow-up such as "어떻게 할까요?" inherits the most recent issue.
    for message in reversed(messages):
        if any(word in message for word in ("기다", "답장", "연락")):
            return "연락할 시간을 하나 정하고 그때까지는 답을 재촉하지 말아 보세요."
        if any(word in message for word in ("만나", "요일", "약속")):
            if planned_time:
                return "시간을 이미 제안했으니 가능한지 답하고, 만날 장소를 한 번 더 확인해 보세요."
            return "가능한 시간을 하나 제안하고 상대가 편한 시간도 물어보세요."
        if any(word in message for word in ("다퉜", "싸웠", "갈등", "사과")):
            return "서로 진정한 뒤, 그때 속상했던 점을 한 가지 말하고 상대의 이야기도 들어 보세요."
    return "원하는 변화를 한 가지로 좁혀 ‘나는 이렇게 해 보고 싶어’라고 말해 보세요."


def advise(state: State) -> dict:
    messages = [turn["text"] for turn in state["history"]]
    current = state["text"]
    summary = state.get("summary")
    if summary:
        action = recommendation(
            [summary, *messages, current], planned_time=bool(re.search(r"\d+시", summary))
        )
        intro = {
            "mongle": "마음이 쓰이는 부분부터 짚어 볼게요. ",
            "ppiyagi": "판독에서 확인한 단서예요. ",
            "luv-and-not": "함께 대화의 단서를 살펴볼게요.\n\n",
        }
        # B's rule model prefixes quotes with metadata. Preserve the exact
        # source for explicit summary requests, and use the clues for advice.
        evidence = summary.partition("주요 발화: ")[2] or summary
        return {"deltas": [intro[state["persona"]], evidence, " " + action]}
    topic = messages[0]
    context = f"처음 말씀하신 “{topic}”"
    if messages[-1] != topic:
        context += f"와 이어서 말한 “{messages[-1]}”"
    action = recommendation([*messages, current])
    if state["persona"] == "luv-and-not":
        return {"deltas": [
            "이야기해 줘서 고마워요. 내 마음도 충분히 챙겨 주세요.",
            f"\n\n{context}에 이어 “{current}”라고 하셨네요. {action}",
        ]}
    approach = {
        "mongle": "내 마음을 먼저 돌봐도 괜찮아요. ",
        "ppiyagi": "확인한 사실과 추측을 나눠 보세요. ",
    }
    return {"deltas": [
        f"{context}에 이어 “{current}”라고 하셨네요. ",
        approach[state["persona"]] + action,
    ]}


builder = StateGraph(State)
builder.add_node("clarify", clarify)
builder.add_node("advise", advise)
builder.add_conditional_edges(
    START, lambda state: "advise" if state["history"] or state.get("summary") else "clarify"
)
builder.add_node("suggest", suggest)
builder.add_edge("clarify", "suggest")
builder.add_edge("advise", "suggest")
builder.add_edge("suggest", END)
graph = builder.compile()
