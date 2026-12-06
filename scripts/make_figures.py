"""Draw the architecture, component and dialogue-flow diagrams (matplotlib)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).resolve().parent.parent / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
C = {"ui": "#dbeafe", "nlu": "#fef9c3", "dm": "#dcfce7", "svc": "#fee2e2", "data": "#ede9fe", "nlg": "#ffedd5"}


def box(ax, x, y, w, h, text, color, fs=9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color, ec="#334155", lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, p, q, label=None, rad=0.0, fs=7.5):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=12, lw=1.2, color="#1e293b", connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 + 0.12, label, ha="center", fontsize=fs, color="#7c2d12",
                bbox=dict(fc="white", ec="none", pad=0.5, alpha=0.85))


def canvas(w, h, title):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis("off")
    ax.set_title(title, fontsize=12, fontweight="bold")
    return fig, ax


# Figure 1: high-level architecture ---------------------------------------------------------
fig, ax = canvas(11, 5.6, "Figure 1 - High-level architecture of the Car Rental Assistant")
box(ax, 0.6, 4.5, 2.6, 0.8, "User\n(CLI  |  HTTP client)", C["ui"])
box(ax, 4.2, 4.5, 3.0, 0.8, "Interface layer\ncli.py  |  api.py (FastAPI)", C["ui"])
arrow(ax, (3.2, 4.9), (4.2, 4.9)); arrow(ax, (4.2, 4.7), (3.2, 4.7))
box(ax, 0.4, 2.8, 10.2, 0.9, "DialogueManager (dialogue_manager.py): per-turn orchestration, corrections, confirmation, tool calls", C["dm"], 10)
arrow(ax, (5.7, 4.5), (5.7, 3.7))
mods = [("NLU\nnlu/\nintents, entities,\ndates", C["nlu"], "analyze"), ("Dialogue state\nstate.py\nslots, pending,\nstage", C["dm"], "read/write"),
        ("Rules\nrules.py\nvalidation,\npricing, late fee", C["dm"], "validate"), ("Policy retriever\nBM25 over\npolicies.json", C["nlu"], "retrieve"),
        ("NLG\nnlg.py\ntemplates", C["nlg"], "render"), ("Mock back end\navailability, quote,\nhold, lookup", C["svc"], "tool calls")]
for i, (t, col, lab) in enumerate(mods):
    x = 0.4 + i * 1.72
    box(ax, x, 0.9, 1.55, 1.3, t, col, 7.5)
    arrow(ax, (x + 0.78, 2.8), (x + 0.78, 2.2))
    ax.text(x + 0.82, 2.45, lab, fontsize=7, color="#7c2d12", ha="left")
box(ax, 8.2, 0.0, 2.4, 0.5, "data/*.json, runtime/holds.json", C["data"], 7.5)
arrow(ax, (9.2, 0.9), (9.2, 0.5))
fig.savefig(OUT / "fig1_architecture.png", dpi=170, bbox_inches="tight"); plt.close(fig)

# Figure 2: user-to-response pipeline / data flow ---------------------------------------------
fig, ax = canvas(11, 4.6, "Figure 2 - User-to-response data flow (one turn)")
steps = [("1 User\nmessage", C["ui"]), ("2 Normalise &\nintent flags", C["nlu"]), ("3 Entities:\ncity - car - age -\nname - ID", C["nlu"]),
         ("4 Dates:\nparse + resolve\nvs. state", C["nlu"]), ("5 Dialogue\nmanager:\nvalidate &\nupdate state", C["dm"]),
         ("6 Tool call\n(availability /\nquote / hold)", C["svc"]), ("7 NLG:\nsummary or\nnext question", C["nlg"])]
x = 0.2
for i, (t, col) in enumerate(steps):
    box(ax, x, 2.2, 1.35, 1.5, t, col, 8)
    if i:
        arrow(ax, (x - 0.25, 2.95), (x, 2.95))
    x += 1.55
box(ax, 0.2, 0.3, 4.4, 1.0, "Side paths: policy Q -> BM25 retrieval + citation;\nbooking ID -> get_booking; out-of-scope -> polite decline", C["data"], 8)
box(ax, 5.2, 0.3, 5.5, 1.0, "Safety rules: nothing is written before an explicit 'yes'; a message that also\ncontains new details is treated as a correction, never as a confirmation", C["nlg"], 8)
arrow(ax, (9.5, 2.2), (9.5, 1.3), "state saved")
fig.savefig(OUT / "fig2_dataflow.png", dpi=170, bbox_inches="tight"); plt.close(fig)

# Figure 3: dialogue state machine -------------------------------------------------------------
fig, ax = canvas(11, 4.8, "Figure 3 - Dialogue state machine")
box(ax, 0.4, 2.0, 2.4, 1.2, "COLLECTING\nslots missing / invalid /\ncar unavailable", C["nlu"])
box(ax, 4.3, 2.0, 2.6, 1.2, "AWAITING_CONFIRMATION\nsummary + price shown", C["dm"])
box(ax, 8.3, 2.0, 2.3, 1.2, "COMPLETED\nbooking ID issued", C["svc"])
arrow(ax, (2.8, 2.8), (4.3, 2.8), "all slots valid &\ncar available", rad=-0.0)
arrow(ax, (4.3, 2.3), (2.8, 2.3), "'no' / any change\n(re-validate + re-check)")
arrow(ax, (6.9, 2.8), (8.3, 2.8), "'yes' and create_hold OK")
ax.text(4.3, 1.55, "write fails: service error -> stays here; car taken -> back to COLLECTING", fontsize=8, color="#7c2d12")
arrow(ax, (9.4, 3.2), (1.6, 3.2), "", rad=0.35)
ax.text(5.5, 4.35, "new booking request (state reset)", fontsize=8, color="#7c2d12", ha="center")
ax.text(1.6, 1.05, "Side effects only in the AWAITING -> COMPLETED transition", fontsize=8, color="#7c2d12")
ax.text(1.6, 0.6, "Service error at write time: reply says 'NO booking was created', state unchanged", fontsize=8, color="#7c2d12")
ax.text(1.6, 0.15, "'start over' / 'never mind' from any stage clears the slots", fontsize=8, color="#7c2d12")
fig.savefig(OUT / "fig3_state_machine.png", dpi=170, bbox_inches="tight"); plt.close(fig)
print("ok")
