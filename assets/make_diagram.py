"""Generate assets/architecture_diagram.png — Refund Sentinel agent workflow."""
from PIL import ImageDraw
from _art import (BLUE, GREEN, MUTED, ORANGE, PURPLE, RED, WHITE, add_particles,
                  arrow, center_text, font, glow_rect, mono, vgradient)

W, H = 1920, 1080
img = vgradient(W, H).convert("RGBA")
img = add_particles(img, n=130)
d = ImageDraw.Draw(img)

# ── Title ──────────────────────────────────────────────────────────────────
d.text((70, 40), "Refund Sentinel — Agent Workflow", font=font("Bold", 50), fill=WHITE)
d.text((72, 104), "ADK 2.0 graph workflow · orchestrator + specialists · MCP tools · security gate · human-in-the-loop",
       font=font("Medium", 26), fill=MUTED)
d.line([72, 150, 1390, 150], fill=(60, 78, 120, 255), width=2)

nf = font("Bold", 29)
rf = font("Regular", 20)
lf = mono(19)
H_ = 104


def node(box, color, title, role):
    glow_rect(img, box, color)
    dd = ImageDraw.Draw(img)
    center_text(dd, (box[0], box[1] + 4, box[2], box[3] - 4),
                [(title, nf, WHITE), (role, rf, MUTED)], gap=9)


def lab(text, x, y, color):
    bb = d.textbbox((0, 0), text, font=lf)
    lw, lh = bb[2] - bb[0], bb[3] - bb[1]
    d.rounded_rectangle([x - lw / 2 - 8, y - lh / 2 - 8, x + lw / 2 + 8, y + lh / 2 + 6],
                        radius=9, fill=(10, 16, 34, 235), outline=color + (255,), width=2)
    d.text((x - lw / 2, y - lh / 2 - bb[1]), text, font=lf, fill=color)


# Row 1
y1 = 185
node((70, y1, 250, y1 + H_), GREEN, "START", "refund event")
node((330, y1, 590, y1 + H_), BLUE, "ingest_node", "parse JSON event")
node((670, y1, 1000, y1 + H_), ORANGE, "security_checkpoint", "PII · injection · rate")
node((1140, y1, 1390, y1 + H_), RED, "security_halt \u26d4", "blocked · no payout")

# assessor
y2 = 335
node((670, y2, 1000, y2 + H_), PURPLE, "assessor (orchestrator)", "delegates via AgentTool")

# sub agents
y3 = 485
node((545, y3, 805, y3 + H_), GREEN, "policy_agent", "order + policy · MCP")
node((865, y3, 1125, y3 + H_), GREEN, "risk_agent", "fraud + duplicate · MCP")

# router
y4 = 635
node((670, y4, 1000, y4 + H_), BLUE, "decision_router", "deterministic thresholds")

# outcomes
y5 = 785
node((300, y5, 560, y5 + H_), GREEN, "auto_approve", "\u2264 $75 · low risk")
node((670, y5, 1000, y5 + H_), BLUE, "human_review \u270b", "RequestInput · HITL")
node((1110, y5, 1370, y5 + H_), RED, "deny", "out of policy / dup")

# finalize (converging, centered, bottom)
y6 = 935
node((670, y6, 1000, y6 + H_), PURPLE, "finalize_node \u2705", "decision + audit log")

# ── MCP side panel ──────────────────────────────────────────────────────────
mp = (1450, 335, 1850, 815)
glow_rect(img, mp, GREEN, radius=24, glow=24, fill=(16, 26, 50), fill_a=235)
dd = ImageDraw.Draw(img)
dd.text((1478, 357), "MCP Server", font=font("Bold", 30), fill=GREEN)
dd.text((1478, 399), "refund_sentinel/mcp_server.py", font=mono(18), fill=MUTED)
ty = 455
for t in ["lookup_order", "check_refund_policy", "score_fraud_risk",
          "check_duplicate_refund", "convert_to_usd"]:
    dd.rounded_rectangle([1478, ty, 1822, ty + 52], radius=12,
                         fill=(24, 36, 66, 255), outline=(70, 120, 110, 255), width=2)
    dd.ellipse([1494, ty + 20, 1506, ty + 32], fill=GREEN + (255,))
    dd.text((1520, ty + 13), t, font=mono(21), fill=WHITE)
    ty += 66
dd.text((1478, 773), "stdio · auto-discovered by MCPToolset", font=mono(16), fill=MUTED)

# ── Arrows ──────────────────────────────────────────────────────────────────
d = ImageDraw.Draw(img)
yc1 = y1 + H_ // 2
arrow(d, (250, yc1), (330, yc1), color=MUTED, lf=lf)
arrow(d, (590, yc1), (670, yc1), color=MUTED, lf=lf)
arrow(d, (1000, yc1), (1140, yc1), color=RED, lf=lf)
lab("SECURITY_EVENT", 1070, yc1 - 44, RED)
# CLEAR down to assessor
arrow(d, (835, y1 + H_), (835, y2), color=GREEN, lf=lf)
lab("CLEAR", 890, (y1 + H_ + y2) // 2, GREEN)
# assessor -> specialists (AgentTool, dashed)
arrow(d, (760, y2 + H_), (675, y3), color=PURPLE, dash=True, lf=lf)
arrow(d, (910, y2 + H_), (995, y3), color=PURPLE, dash=True, lf=lf)
lab("AgentTool", 700, (y2 + H_ + y3) // 2 + 6, PURPLE)
# specialists -> router (findings)
arrow(d, (835, y3 + H_), (835, y4), color=BLUE, lf=lf)
lab("findings", 895, (y3 + H_ + y4) // 2, BLUE)
# router -> outcomes
arrow(d, (720, y4 + H_), (450, y5), color=GREEN, lf=lf)
lab("AUTO_APPROVE", 520, (y4 + H_ + y5) // 2 - 4, GREEN)
arrow(d, (835, y4 + H_), (835, y5), color=BLUE, lf=lf)
lab("HUMAN_REVIEW", 835, (y4 + H_ + y5) // 2, BLUE)
arrow(d, (950, y4 + H_), (1230, y5), color=RED, lf=lf)
lab("DENY", 1150, (y4 + H_ + y5) // 2 - 4, RED)
# outcomes -> finalize (three distinct converging edges)
arrow(d, (430, y5 + H_), (700, y6 + 20), color=GREEN, lf=lf)
arrow(d, (835, y5 + H_), (835, y6), color=BLUE, lf=lf)
arrow(d, (1240, y5 + H_), (970, y6 + 20), color=RED, lf=lf)
# MCP -> specialists (dashed)
arrow(d, (1450, 560), (1125, y3 + 50), color=GREEN, dash=True, width=3, head=12, lf=lf)

# Legend
ly = 1035
lx = 72
for txt, col in [("orchestrator/finalize", PURPLE), ("agents/approve", GREEN),
                 ("flow & HITL", BLUE), ("security gate", ORANGE), ("block/deny", RED)]:
    d.ellipse([lx, ly, lx + 15, ly + 15], fill=col + (255,))
    d.text((lx + 23, ly - 4), txt, font=mono(18), fill=MUTED)
    lx += d.textbbox((0, 0), txt, font=mono(18))[2] + 66

img.convert("RGB").save("architecture_diagram.png", "PNG")
print("wrote architecture_diagram.png", img.size)
