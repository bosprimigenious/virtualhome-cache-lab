#!/usr/bin/env python3
"""Build the course report (.docx, school template) from results/numbers.json.

    python report/build_report.py results/numbers.json report/template.docx report/题目3-实验报告.docx

Every number in the text and the tables is read from the numbers file.
"""
import copy
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, Twips

ROOT = Path(__file__).resolve().parents[1]
N = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
FIG_MOCK, FIG_7B, FIG_EXTRA = ROOT / "results/figs_mock60_col", ROOT / "results/figs_qwen7b_col", ROOT / "results/figs_report"

# ---------------------------------------------------------------- document helpers (template layout)
# Template: A4, title block in one column, body in two columns (space 425 twips, line grid 312);
# wide tables / figures go into one-column continuous sections, as in the template's figure example.
doc = Document(sys.argv[2])
body = doc.element.body
for child in list(body):
    if child.tag != qn("w:sectPr"):
        body.remove(child)
FINAL_SECT = body.find(qn("w:sectPr"))
PAGE_TW = 11906 - 2 * 964
COL_TW = (PAGE_TW - 425) // 2
PAGE_CM, COL_CM = PAGE_TW / 567, COL_TW / 567
CUR_COLS = [1]


def set_cols(sect, n):
    cols = sect.find(qn("w:cols"))
    for c in cols.findall(qn("w:col")):
        cols.remove(c)
    if n > 1:
        cols.set(qn("w:num"), str(n))
    elif cols.get(qn("w:num")) is not None:
        del cols.attrib[qn("w:num")]
    cols.set(qn("w:space"), "425")
    t = sect.find(qn("w:type"))
    if t is not None:
        t.set(qn("w:val"), "continuous")


def columns(n):
    """Start a continuous section with n columns (ends the current section)."""
    if n == CUR_COLS[0]:
        return
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    sp = OxmlElement("w:spacing")
    for k, v in (("before", "0"), ("after", "0"), ("line", "20"), ("lineRule", "exact")):
        sp.set(qn(f"w:{k}"), v)
    pPr.append(sp)
    sect = copy.deepcopy(FINAL_SECT)
    set_cols(sect, CUR_COLS[0])
    pPr.append(sect)
    CUR_COLS[0] = n


def font(run, size=10.5, east="宋体", latin="Times New Roman", bold=False, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = latin
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    for key in ("w:ascii", "w:hAnsi"):
        fonts.set(qn(key), latin)
    fonts.set(qn("w:eastAsia"), east)


MATH = re.compile(r"\$([^$]+)\$")


def math_runs(expr, sub=False):
    """$...$ markup: single letters (variables) italic, longer words upright, _x / _{xy} subscript."""
    out, i = [], 0
    while i < len(expr):
        ch = expr[i]
        if ch == "_":
            if expr[i + 1] == "{":
                j = expr.index("}", i)
                inner, i = expr[i + 2:j], j + 1
            else:
                inner, i = expr[i + 1], i + 2
            out += math_runs(inner, True)
        elif ch.isascii() and ch.isalpha() or ch in "ΔπΣ":
            j = i
            while j < len(expr) and (expr[j].isascii() and expr[j].isalpha() or expr[j] in "ΔπΣ"):
                j += 1
            word = expr[i:j]
            out.append((word, len(word) == 1, sub))
            i = j
        else:
            out.append((ch, False, sub))
            i += 1
    return out


def add_text(p, text, size, east, latin="Times New Roman", bold=False, italic=False):
    for k, seg in enumerate(MATH.split(text)):
        if not seg:
            continue
        pieces = [(seg, italic, False)] if k % 2 == 0 else math_runs(seg)
        for t, it, sub in pieces:
            run = p.add_run(t)
            font(run, size=size, east=east, latin=latin, bold=bold, italic=it)
            if sub:
                run.font.subscript = True


def set_indent(p, chars, size):
    ind = p._p.get_or_add_pPr().get_or_add_ind()
    ind.set(qn("w:firstLineChars"), str(int(chars * 100)))
    ind.set(qn("w:firstLine"), str(int(chars * size * 20)))


def paragraph(parts, indent=True, align=None, size=10.5, east="宋体", before=0, after=0, keep=False,
              style="Body Text Indent"):
    p = doc.add_paragraph()
    p.style = doc.styles[style]
    fmt = p.paragraph_format
    fmt.space_before, fmt.space_after = Pt(before), Pt(after)
    fmt.keep_with_next = keep
    set_indent(p, 2 if indent else 0, size)
    if align is not None:
        p.alignment = align
    if isinstance(parts, str):
        parts = [parts]
    for part in parts:
        if isinstance(part, str):
            part = (part, {})
        text, st = part
        add_text(p, text, st.get("size", size), st.get("east", east), st.get("latin", "Times New Roman"),
                 st.get("bold", False), st.get("italic", False))
    return p


def B(text):
    return (text, {"bold": True, "east": "黑体", "latin": "黑体"})


def heading(text, level):
    if level == 1:  # 一级标题：Heading 2 样式，小四黑体
        p = paragraph([(text, {"east": "黑体", "latin": "Arial", "bold": True})], indent=False, size=12,
                      before=12, after=6, keep=True, style="Heading 2")
        p.paragraph_format.line_spacing = 1.0
        return p
    # 二级标题：五号黑体
    return paragraph([(text, {"east": "黑体", "latin": "Arial", "bold": True})], indent=False, keep=True,
                     before=6, after=2, style="Normal")


FIG_NO, TAB_NO = [0], [0]


def figure(path, en, zh, wide=False):
    assert Path(path).exists(), path
    FIG_NO[0] += 1
    if wide:
        columns(1)
    p = doc.add_paragraph()
    p.style = doc.styles["Normal"]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(4)
    p.add_run().add_picture(str(path), width=Cm(13.5 if wide else COL_CM - 0.4))
    paragraph([(f"Fig. {FIG_NO[0]}  {en}", {"size": 9})], indent=False, align=WD_ALIGN_PARAGRAPH.CENTER,
              size=9, keep=True, style="Normal")
    paragraph([(f"图{FIG_NO[0]}  {zh}", {"size": 9})], indent=False, align=WD_ALIGN_PARAGRAPH.CENTER,
              size=9, after=6, style="Normal")
    if wide:
        columns(2)
    return FIG_NO[0]


def border(cell, **sides):
    tcpr = cell._element.get_or_add_tcPr()
    borders = tcpr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcpr.append(borders)
    for side, sz in sides.items():
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single" if sz else "nil")
        if sz:
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:color"), "000000")
        borders.append(el)


def table(en, zh, header, rows, widths, wide=False):
    """Three-line table; captions 小五黑体 (Chinese and English), cells 小五."""
    assert sum(widths) <= (PAGE_CM if wide else COL_CM) + 0.01, (en, sum(widths))
    TAB_NO[0] += 1
    if wide:
        columns(1)
    for text in (f"Table {TAB_NO[0]}  {en}", f"表{TAB_NO[0]}  {zh}"):
        paragraph([(text, {"size": 9, "east": "黑体", "latin": "黑体", "bold": True})], indent=False,
                  align=WD_ALIGN_PARAGRAPH.CENTER, size=9, before=4 if text.startswith("T") else 0,
                  keep=True, style="Normal")
    t = doc.add_table(rows=len(rows) + 1, cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._element.tblPr
    for gc, w in zip(t._element.tblGrid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(int(Cm(w).twips)))
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(int(sum(Cm(w).twips for w in widths))))
    tblW.set(qn("w:type"), "dxa")
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    tb = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "nil")
        tb.append(el)
    tblPr.append(tb)
    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), "40")
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)
    for r, values in enumerate([header] + rows):
        for c, value in enumerate(values):
            cell = t.cell(r, c)
            cell.text = ""
            p = cell.paragraphs[0]
            snap = OxmlElement("w:snapToGrid")
            snap.set(qn("w:val"), "0")
            p._p.get_or_add_pPr().append(snap)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.keep_with_next = r < len(rows)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c == 0 else WD_ALIGN_PARAGRAPH.CENTER
            add_text(p, str(value), 9, "宋体")
            sides = {"top": 12, "bottom": 6} if r == 0 else {}
            if r == len(rows):
                sides["bottom"] = 12
            if sides:
                border(cell, **sides)
            cell.width = Cm(widths[c])
        t.rows[r]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    order = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW",
             "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"]
    kids = sorted(tblPr, key=lambda e: order.index(e.tag.split("}")[1]))
    for e in kids:
        tblPr.append(e)  # re-append in schema order
    paragraph("", indent=False, size=6, style="Normal")
    if wide:
        columns(2)
    return TAB_NO[0]


def equation(expr, number):
    """Centred formula, number right-aligned at the column edge."""
    p = paragraph("", indent=False, style="Normal", before=2, after=2)
    ts = p.paragraph_format.tab_stops
    ts.add_tab_stop(Twips(COL_TW // 2), WD_TAB_ALIGNMENT.CENTER)
    ts.add_tab_stop(Twips(COL_TW), WD_TAB_ALIGNMENT.RIGHT)
    add_text(p, "\t" + expr + f"\t({number})", 10.5, "宋体")
    return p


def bullet(parts, mark):
    return paragraph([mark + " "] + (parts if isinstance(parts, list) else [parts]), indent=True)


# ---------------------------------------------------------------- numbers
def pct(x, d=1):
    return f"{100 * x:.{d}f}%"


D60, D40 = N["data60"], N["data40"]
M, Q, R = N["mock"], N["qwen7b"], N["qwen35b"]
S7, S35 = N["qwen7b_stale_split"], N["qwen35b_stale_split"]
A7, A35 = N["qwen7b_answer_accuracy"], N["qwen35b_answer_accuracy"]
AUD = {k: v["counts"] for k, v in N["audit"].items()}
ABL = N["audit_fine_with_states"]
REF = N["reference_check"]
MAN7, MAN35 = N["qwen7b_manifest"], N["qwen35b_manifest"]
ORDER = ["none_fine", "fixed-k3_fine", "fixed-k5_fine", "fixed-k10_fine", "dependency_fine", "dependency_coarse"]
NAME = {"none_fine": "无缓存", "fixed-k3_fine": "固定步数 $k$=3", "fixed-k5_fine": "固定步数 $k$=5",
        "fixed-k10_fine": "固定步数 $k$=10", "dependency_fine": "依赖失效·细粒度", "dependency_coarse": "依赖失效·粗粒度"}
REQ = D60["requests"]
assert all(M[l]["llm_calls"] == Q[l]["llm_calls"] == R[l]["llm_calls"] for l in ORDER)
assert all(M[l]["llm_calls"] + M[l]["reuse_events"] == REQ for l in ORDER)
calls = {l: M[l]["llm_calls"] for l in ORDER}
red = {l: 1 - calls[l] / calls["none_fine"] for l in ORDER}
lat7 = {l: Q[l]["llm_latency_total"] for l in ORDER}
lat35 = {l: R[l]["llm_latency_total"] for l in ORDER}
per7 = {l: Q[l]["llm_latency_avg"] for l in ORDER}
fine, coarse = "dependency_fine", "dependency_coarse"
aud = lambda l, k, part="total": AUD[l][k][part]  # noqa: E731
ex = lambda l, kind, action: next(e for e in N["audit"][l]["examples"][kind] if e["action"].startswith(action))  # noqa: E731
loc_s = lambda e: f"（{e['room'] if isinstance(e, dict) else ''}）"  # noqa: E731


def where(answer):
    c = answer.get("container")
    return f"{answer['room']}" + (f"的{c}" if c else "（无容器）")


ex_fine_grab = ex(fine, "false_invalidation", "[Grab]")
ex_fine_walk = ex(fine, "false_invalidation", "[Walk]")
ex_coarse_grab = ex(coarse, "missed_invalidation", "[Grab]")
ex_coarse_open = ex(coarse, "missed_invalidation", "[Open]")
ex_k5_put = ex("fixed-k5_fine", "missed_invalidation", "[PutBack]")
ex_coarse_walk = ex(coarse, "false_invalidation", "[Walk]")
acc7 = {k: A7["accuracy"][k]["rate"] for k in ("location", "summary")}
acc35 = {k: A35["accuracy"][k]["rate"] for k in ("location", "summary")}
wf7 = A7["wrong_fields"]
lat_red7 = 1 - lat7[fine] / lat7["none_fine"]
lat_red35 = 1 - lat35[fine] / lat35["none_fine"]
stale_rate7 = {l: Q[l]["stale_reuse_rate"] for l in ORDER}
miss_k = [aud(l, "missed_invalidation") for l in ("fixed-k3_fine", "fixed-k5_fine", "fixed-k10_fine")]
false_k = [aud(l, "false_invalidation") for l in ("fixed-k3_fine", "fixed-k5_fine", "fixed-k10_fine")]
jumps = D60["within_session_discontinuities"]
dup = D60["duplicate_classes"]
ET7n, ET7f = N["qwen7b_error_types"]["none_fine"], N["qwen7b_error_types"]["dependency_fine"]
etype = lambda et, t, field=None: sum(x["count"] for x in et["fields"] if x["type"] == t and field in (None, x["field"]))  # noqa: E731
fmt_only = ET7f["events"].get("summary.only_extra_container", 0)
real_err7 = S7[fine]["model_error"] - fmt_only
assert fmt_only + real_err7 == Q[fine]["stale_reuse"] and S7[fine]["state_stale"] == 0

# ---------------------------------------------------------------- title (template header, one column)
p = paragraph([("实践任务题目：", {"size": 16, "east": "黑体", "bold": True}),
               ("基于VirtualHome状态轨迹的智能体缓存复用与失效管理", {"size": 16, "east": "黑体", "bold": True})],
              indent=False, size=16, before=12, after=7.8, style="Subtitle")
paragraph([("小组成员：张恒基（队长，2024210926）、尹浩铭（2024210910）",
            {"size": 14, "east": "仿宋", "latin": "仿宋"})], indent=False, size=14, after=6, style="Normal")
columns(2)

# ---------------------------------------------------------------- 1 background
heading("1 实验任务背景介绍", 1)
paragraph("家庭场景中的智能体需要在多步交互里反复确认物品在哪里、容器是否打开、电器是否开启。以大语言模型为推理核心时，"
          "每一次确认都对应一次模型调用[3-4]。连续任务的大部分步骤只改变环境的一小部分：智能体走到另一个房间，不会改变厨房里"
          "盘子的位置；打开冰箱，也不会改变卧室台灯的状态。对这些步骤直接复用历史结果，可以在不损失正确性的前提下省去推理[5]。")
paragraph("复用的风险在于过期。物品被放回橱柜、被角色拿起或者容器被打开以后，旧的位置描述和环境摘要不再成立；若缓存没有及时"
          "失效，智能体就会基于错误信息决策。因此缓存问题的核心是失效判定：既不能把无关变化当成失效而白白重算（误失效），"
          "也不能放过相关变化而继续复用（漏失效）。")
paragraph("本实验以VirtualHome状态图[1-2]为平台，在实验包提供的预录制状态轨迹和实验框架上完成。本文的主要工作包括4个方面：")
for i, text in enumerate([
        "补全了实验包的四处留白：细粒度依赖集合提取、基于依赖集合与状态差分求交的失效判定、固定步数过期判定和语义等价判定，"
        "实验包自带的全部单元测试通过；",
        "发现并修正了实验包给出的粗粒度起点实现永远不会失效的问题，使粗、细两种粒度的对比有意义；",
        f"按指导书要求使用全部{D60['tasks_used']}个任务，在Mock后端和Qwen2.5-7B-Instruct上完成三类策略的对比，"
        f"并以qwen3.6-35b-a3b作对照，检验结论是否依赖具体模型；",
        "对失效判定逐次审计漏失效与误失效，给出典型案例，并把真实模型下的错误复用按成因拆分。"], 1):
    paragraph(f"{i}) {text}")

# ---------------------------------------------------------------- 2 related
heading("2 相关技术介绍", 1)
heading("2.1 VirtualHome状态图与状态轨迹", 2)
paragraph("VirtualHome[1]用程序化的动作脚本模拟家庭活动，环境状态表示为图：节点是物体（如plate、fridge），节点带有状态"
          "（OPEN、CLOSED、ON、OFF、CLEAN等），边表示物体间关系（IN、ON、CLOSE_TO、HOLDS_RH等）。Watch-And-Help[2]在其上录制"
          "了多智能体协作数据。状态轨迹是任务执行过程中逐步的状态图序列，每个动作只改变图的局部，这正是缓存可以复用的前提。")
heading("2.2 智能体中的推理结果缓存", 2)
paragraph("ReAct[3]等智能体框架在“思考—行动—观察”循环中反复调用语言模型，综述[4]系统梳理了以大语言模型为核心的智能体的构成与应用，每一步感知和决策都依赖模型推理。"
          "文献[5]研究了为语言模型智能体缓存中间结果以降低开销。与按输入文本完全匹配的缓存不同，本实验缓存的是对环境状态的"
          "描述，失效与否取决于环境是否发生了与该结果相关的变化。")
heading("2.3 缓存失效策略", 2)
paragraph("常见的失效策略有两类：一是基于时间的过期（time-to-live），条目生成后固定时长内有效，实现简单但与内容无关；"
          "二是基于依赖的失效，记录每条结果读取了哪些数据，数据变化时只使与之相关的条目失效。后者的关键是依赖集合的粒度："
          "粒度越细，越不容易把无关变化误判为失效，但需要准确覆盖所有相关的状态元素，否则会漏判。")
heading("2.4 结构化输出与语义等价判定", 2)
paragraph("小语言模型的输出存在措辞波动。指导书建议让模型输出JSON结构化结果，再用归一化后比较、关键词匹配或轻量语义相似度"
          "判断两条结果是否等价。本实验采用基于规则的逐字段归一化比较，规则见3.5节。")

# ---------------------------------------------------------------- 3 modeling
heading("3 缓存建模与失效判定", 1)
heading("3.1 实验框架与数据", 2)
paragraph(f"实验完全基于实验包提供的框架（图1）：轨迹回放环境TrajectoryEnv逐步给出状态图，主循环在每步先用状态差分通知缓存"
          f"策略（on_step），再为任务的每个目标物体请求一次位置描述、为环境请求一次摘要；请求经get_or_compute决定复用或调用模型，"
          f"调用时同时提取依赖集合写入缓存条目。只在发生复用时，评测模块把复用结果与该步的gold做语义等价判定。")
figure(FIG_EXTRA / "fig_pipeline.png", "Experiment pipeline of the lab package framework", "实验包框架的实验流程", wide=True)
paragraph(f"数据规模见表1。指导书要求“评测使用全部5个会话（共60个任务）”，实验包README也写明每会话12个连续任务；但实验包的"
          f"sessions.json由生成器以默认的每会话8个任务生成，只引用了{D40['tasks_used']}个任务。本文不改动任何任务文件，"
          f"用生成器自带的generate_sessions函数按每会话12个任务重新划分（data60），作为主实验数据；原划分只用于和实验包参考"
          f"结果对齐（4.2节）。会话内有{len(jumps)}处相邻任务的状态不连续（后一任务的初始图与前一任务的末状态不同），框架在"
          f"任务交界处同样计算状态差分，依赖失效会把这类跳变当作普通状态变化处理，无需额外处理。")
table("Dataset and experiment setting", "数据集与实验设置", ["项目", "数值"], [
    ["会话数/任务数", f"{D60['sessions']} / {D60['tasks_used']}（每会话{D60['tasks_per_session'][0]}个）"],
    ["动作步数", D60["steps"]],
    ["每种策略请求数", f"{REQ}（位置{REQ // 2}，摘要{REQ // 2}）"],
    ["状态图节点/边", f"{D60['nodes']} / {D60['edges']}"],
    ["房间", "、".join(D60["rooms"])],
    ["同类多实例物体", "、".join(f"{k}×{v}" for k, v in dup.items())],
    ["动作分布", "、".join(f"{k.strip('[]')} {v}" for k, v in D60["actions"].items())],
    ["会话内状态跳变", f"{len(jumps)}处"],
], widths=[2.8, 5.6])

heading("3.2 缓存条目与三种策略", 2)
paragraph("缓存条目由实验包的CacheEntry定义，记录键（位置描述为(\"location\", 物体)，环境摘要为(\"summary\",)）、"
          "模型生成的文本、生成时的全局步数$t_c$和依赖集合$D$。设当前全局步数为$t$，本步状态差分（新增与删除的规范化token）"
          "为$Δ_t$，三种策略的复用条件如下：")
bullet("无缓存：每次请求都调用模型；", "①")
bullet(["固定步数过期：条目在生成后$k$步内有效，"], "②")
equation("$t$ − $t_c$ < $k$", 1)
bullet(["依赖失效：每步对所有条目判定，交集非空即删除条目（实验包留白on_step），下次请求时重新调用模型；"], "③")
equation("$D$ ∩ $Δ_t$ ≠ ∅ ⟹ 失效", 2)
paragraph("状态差分由实验包的StateGraph.diff给出，token形如node:12:state:CLEAN、edge:12:ON:11，状态翻转CLOSED→OPEN表现为"
          "删除一个状态token并新增一个状态token。")

heading("3.3 依赖集合设计", 2)
paragraph([B("细粒度位置依赖。"),
           "位置描述的答案是(物体, 直接容器, 房间)，因此依赖集合包含：目标类别所有实例的节点与类别token；从目标出发沿IN/ON边"
           "向上直到房间的支撑链（边token与链上容器的节点token）；所有角色对目标的HOLDS_RH/HOLDS_LH边token——无论当前是否存在，"
           "这样拿起（边出现）和放下（边消失）都会与差分相交，满足指导书对抓取关系的要求；被持有时再沿持有者的IN/ON链向上；"
           "以及目标到每个房间的潜在IN/ON边，使物体被直接移到其他房间时也能被发现。"])
paragraph([B("细粒度摘要依赖。"),
           "摘要的每个槽位是“状态 in 房间”，因此依赖集合包含每个关键类别物体的状态token（包括当前不具有的状态，"
           "使状态出现也能相交）和它到各房间的IN边token；容器不属于摘要内容，不纳入依赖。"])
paragraph([B("去掉位置依赖中的状态token。"),
           f"最初的位置依赖把支撑链上各节点的状态也放进依赖集合。审计发现打开柜子、开关水槽都会使盘子的位置描述失效，"
           f"而位置答案与状态无关。去掉状态token后，在全部{REQ}次请求上，调用从{ABL['llm_calls']}次降到{calls[fine]}次，"
           f"误失效从{ABL['counts']['false_invalidation']['total']}次降到{aud(fine, 'false_invalidation')}次，"
           f"漏失效保持为{aud(fine, 'missed_invalidation')}（Mock审计，口径见3.6节）。"])
paragraph([B("粗粒度与起点实现的问题。"),
           "实验包给出的粗粒度起点实现把位置依赖写成房间token（如room:3），单元测试也要求这一格式；但状态差分只包含node与edge"
           "形式的token，room:token永远不会出现在差分中，因此粗粒度条目从不失效。实验包参考结果中粗粒度"
           f"{REF['coarse-starter'][1]['llm_calls']}次调用、错误复用率{pct(REF['coarse-starter'][1]['stale_reuse_rate'])}正是"
           "这一现象，本文按原样复现了该数字（表2）。为保留测试要求的依赖格式，本文在失效判定一侧把差分投影到房间层面："
           "差分中出现或消失的IN边$edge:x:IN:r$记为$room:r$，即房间$r$内的物体集合发生了变化："])
equation("$π$($Δ$) = {$room:r$ | $edge:x:IN:r$ ∈ $Δ$}", 3)
paragraph("这样粗粒度只关心物体在哪个房间：同一房间内的拿起、放下和状态变化不可见（可能漏失效），而任何物体进出该房间都会"
          "使依赖该房间的所有条目失效（可能误失效），与“按房间”的粗粒度含义一致。")

heading("3.4 模型接入与提示模板", 2)
paragraph(f"主实验使用Qwen2.5-7B-Instruct[6]，通过硅基流动平台的OpenAI兼容接口调用，客户端为实验包自带的llm/client.py，"
          f"解码参数temperature={MAN7['temperature']}、最大生成长度{MAN7['max_tokens']} token，六组策略使用同一模型、"
          f"同一套提示和相同参数。阿里云百炼平台已不再提供Qwen2.5-7B等7B级模型，作为对照，本文另用百炼上的开源模型"
          f"qwen3.6-35b-a3b（总参数35B、每次推理激活约3B）重复全部实验，调用时关闭思考模式，使生成长度同样不超过256 token。"
          f"位置描述的提示给出目标物体的邻域子图，摘要的提示给出完整状态图，两者都要求只输出JSON。")
paragraph("试运行中发现实验包的摘要提示与gold格式不一致，本文对摘要提示做了两处澄清（位置提示未改动）：")
bullet("原提示要求描述“状态和位置”，示例写成“CLEAN in cabinet”这类容器形式，而gold的槽位是“状态 in 房间”，模型据示例"
       "回答容器时被判错。修改后明确要求“<STATES> in <room>”，只写房间；", "①")
bullet(f"场景中{'、'.join(dup)}各有两个实例，gold描述id最小的实例（生成器的find函数取第一个），原提示没有说明，模型常把两个实例"
       f"合并描述（如“OFF OFF in kitchen bathroom”）。修改后要求同类多实例时只描述id最小的一个。", "②")
paragraph(f"两处修改只消除歧义，不针对模型的具体错误调整。修改后在第0个会话上的{N['promptcheck_s0']['calls']}次调用中，"
          "剩余错误均为模型自身错误（漏写状态、编造容器等），不再继续针对gold调整提示。")

heading("3.5 语义等价判定", 2)
paragraph("判定在实验包留白judge.py中实现：两条结果都为空视为等价，一空一非空不等价；否则对两者键的并集逐字段比较归一化结果。"
          "单值的归一化规则为：")
for i, text in enumerate([
        "转小写、去首尾空白，None、\"null\"、\"none\"和空串统一为null；",
        "去掉状态图记法中的节点编号，如“cabinet(7)”记为“cabinet”；",
        "多词同义词替换（living room→livingroom、coffee table→coffeetable、refrigerator→fridge等）；",
        "标点只作分隔，去掉冠词the/a/an、连接词and和生成器为无状态物体填写的占位词IDLE；",
        "逐词去复数，最后按词排序，使“CLOSED, OFF in kitchen”与“OFF CLOSED in kitchen”等价。"], 1):
    paragraph(f"{i}) {text}")
paragraph("规则只处理书写形式，不放宽语义：房间、容器或状态集合不同的结果仍判为不等价。")

heading("3.6 评测口径", 2)
paragraph("指标按指导书第4节定义，由实验包的metrics.py和evaluate.py计算：设复用事件数为$U$，其中与基准等价的有效复用$V$、"
          "不等价的错误复用$S$，则有效复用比例为$V/U$，错误复用率为$S/U$；模型调用次数只统计决策用调用；推理耗时为模型调用的总耗时，"
          "不含状态图处理与缓存查询。")
paragraph("基准采用实验包为每步提供的gold（--oracle gold）。实验包的另一选项shadow在复用时调用模型重算作为基准，但这些评估调用"
          "会计入模型调用次数，违背指导书“评估用重算与决策用调用分开统计”的要求，因此未采用。")
paragraph([B("失效判定审计。"),
           "为统计漏失效与误失效，本文用Mock后端（直接返回gold，缓存内容即生成时的gold）重放每种策略，对每次判定比较缓存内容与"
           "当前步gold：复用且gold已变为漏失效，复用且gold未变为正确保留；失效（依赖失效的删除或固定步数的到期重算）且gold已变为"
           "正确失效，gold未变为误失效。缓存判定只取决于状态图和步数，与模型输出无关，真实模型运行的判定序列与Mock逐事件相同"
           "（4.4节已核对）。"])
paragraph([B("错误复用的成因拆分。"),
           "真实模型下复用结果是模型生成的答案，错误复用有两种来源：状态已变而缓存未失效（即漏失效），或状态未变但答案在生成时就"
           "与gold不一致。把真实运行与Mock运行的复用事件逐一对应，Mock中无效的记为前者，否则记为后者。"])

# ---------------------------------------------------------------- 4 experiments
heading("4 实验测试", 1)
heading("4.1 实验环境", 2)
paragraph(f"代码为实验包原有框架加上补全的四个留白文件，实验包自带的单元测试全部通过。主实验每种策略{REQ}次请求，"
          f"Mock后端用于验证流程和失效审计，真实模型结果来自Qwen2.5-7B-Instruct（硅基流动）与qwen3.6-35b-a3b（百炼）"
          f"各一轮完整运行，每次调用的原始回复均有日志记录。")

heading("4.2 与实验包参考结果对齐", 2)
rows = []
for key, name in [("none", "无缓存"), ("fixed-k3", "固定步数 $k$=3"), ("fixed-k5", "固定步数 $k$=5"),
                  ("coarse-starter", "粗粒度（起点实现）"), ("fine-session0", "细粒度（第0会话）")]:
    ours, ref = REF[key]
    rows.append([name, ours["llm_calls"], ours["reuse_events"], ours["stale_reuse"], pct(ours["stale_reuse_rate"]),
                 ref["llm_calls"], ref["reuse_events"], ref["stale_reuse"], pct(ref["stale_reuse_rate"])])
paragraph(f"在实验包原划分上，无缓存、固定步数$k$=3/5和粗粒度起点实现的调用、复用和错误复用与参考结果逐项相同，说明回放、"
          f"固定步数判定和评测口径与实验包一致。参考结果的细粒度只覆盖第0个会话，本文细粒度在该会话上调用"
          f"{REF['fine-session0'][0]['llm_calls']}次、参考为{REF['fine-session0'][1]['llm_calls']}次，两者错误复用均为0，"
          f"差别来自依赖集合设计的不同。")
table("Comparison with the package reference results (mock, original 40-task split)",
      "与实验包参考结果的对照（Mock，原40任务划分）",
      ["配置", "调用", "复用", "错误复用", "错误复用率", "参考调用", "参考复用", "参考错误", "参考错误率"],
      rows, widths=[3.3, 1.1, 1.1, 1.7, 2.0, 1.7, 1.7, 1.7, 1.9], wide=True)

heading("4.3 主实验结果", 2)
rows = []
for l in ORDER:
    q = Q[l]
    rows.append([NAME[l], q["llm_calls"], "—" if l == "none_fine" else pct(red[l]), q["reuse_events"],
                 "—" if not q["reuse_events"] else pct(q["valid_reuse_rate"]),
                 "—" if not q["reuse_events"] else pct(q["stale_reuse_rate"]),
                 f"{q['llm_latency_total']:.1f}", f"{q['llm_latency_avg']:.2f}"])
paragraph(f"细粒度依赖失效把调用减少{pct(red[fine])}，推理耗时从{lat7['none_fine']:.1f} s降到{lat7[fine]:.1f} s。"
          f"固定步数随$k$增大调用持续减少，但错误复用率从{pct(stale_rate7['fixed-k3_fine'])}升到"
          f"{pct(stale_rate7['fixed-k10_fine'])}；$k$=3的调用（{calls['fixed-k3_fine']}次）与细粒度（{calls[fine]}次）相近，"
          f"错误复用却明显更多。粗粒度调用少于细粒度，错误复用率为{pct(stale_rate7[coarse])}。")
table("Main results with Qwen2.5-7B-Instruct (480 requests per strategy)", "Qwen2.5-7B-Instruct主实验结果（每种策略480次请求）",
      ["策略", "调用", "调用减少", "复用", "有效复用比例", "错误复用率", "总耗时/s", "单次/s"],
      rows, widths=[3.3, 1.3, 1.7, 1.3, 2.3, 2.1, 1.9, 1.6], wide=True)
figure(FIG_7B / "fig_calls_stale.png", "LLM calls and stale reuse rate (Qwen2.5-7B-Instruct)",
       "模型调用次数与错误复用率（Qwen2.5-7B-Instruct）")
paragraph(f"需要说明的是，细粒度在Qwen2.5-7B下的错误复用率仍有{pct(stale_rate7[fine])}，这并不是失效判定的问题，"
          f"而是模型答案本身的错误：这个口径直接拿复用的答案和gold比较，生成时就答错的答案在被复用时也记为错误复用。"
          f"4.4节把两类原因分开。")

heading("4.4 错误复用的成因", 2)
rows = []
for l in ORDER[1:]:
    a, b = S7[l], S35[l]
    rows.append([NAME[l], a["reuse"], a["valid"], a["state_stale"], a["model_error"], b["valid"], b["state_stale"], b["model_error"]])
paragraph("表4中“漏失效”即状态已变而缓存仍被复用，“答案原错”即状态未变但被复用的答案在生成时就与gold不一致。", indent=True)
table("Causes of reuse errors", "复用结果的分类",
      ["策略", "复用", "7B有效", "7B漏失效", "7B答案原错", "35B有效", "35B漏失效", "35B答案原错"],
      rows, widths=[3.1, 1.1, 1.5, 1.8, 2.1, 1.6, 1.9, 2.3], wide=True)
figure(FIG_EXTRA / "fig_stale_split.png", "Reuse outcomes split by cause", "复用结果按成因拆分", wide=True)
paragraph(f"两个模型的判定序列与Mock逐事件相同，因此“漏失效”一列在两个模型上基本一致：固定步数$k$=3/5/10为"
          f"{S7['fixed-k3_fine']['state_stale']}/{S7['fixed-k5_fine']['state_stale']}/{S7['fixed-k10_fine']['state_stale']}次"
          f"（7B），粗粒度{S7[coarse]['state_stale']}次，细粒度{S7[fine]['state_stale']}次，与Mock审计的"
          f"{aud('fixed-k3_fine', 'missed_invalidation')}/{aud('fixed-k5_fine', 'missed_invalidation')}/"
          f"{aud('fixed-k10_fine', 'missed_invalidation')}、{aud(coarse, 'missed_invalidation')}、"
          f"{aud(fine, 'missed_invalidation')}次相比只少几次——模型的旧答案偶尔恰好与变化后的gold一致，被计为有效复用。“答案原本错误”一列只取决于模型："
          f"Qwen2.5-7B下细粒度为{S7[fine]['model_error']}次，qwen3.6-35b-a3b下仅{S35[fine]['model_error']}次。"
          f"也就是说，缓存策略决定会不会把过期信息交给智能体，模型能力决定被缓存的答案本身是否正确，"
          f"细粒度依赖失效在两个模型上都没有引入过期信息。")
xc = ET7f["examples"]["extra_container"]
paragraph(f"进一步看Qwen2.5-7B细粒度的{S7[fine]['model_error']}次“答案原错”：其中{fmt_only}次只是摘要多写了容器"
          f"（如gold为“{xc['gold']}”，模型回答“{xc['model']}”），状态和房间都正确，但违反了提示中“只写房间”的要求，"
          f"按3.5节的规则判为不等价；其余{real_err7}次为实例混淆、状态错误和编造容器（见4.7节）。判定规则没有因此放宽；"
          f"若不计多写容器，细粒度的错误复用为{real_err7}次（{pct(real_err7 / Q[fine]['reuse_events'])}）。")

heading("4.5 失效判定的准确率分析", 2)
rows = [[NAME[l], aud(l, "correct_retention"), aud(l, "missed_invalidation"), aud(l, "correct_invalidation"),
         aud(l, "false_invalidation")] for l in ORDER[1:]]
table("Invalidation decisions audited against gold (mock)", "失效判定审计（Mock）",
      ["策略", "正确保留", "漏失效", "正确失效", "误失效"], rows, widths=[2.6, 1.45, 1.45, 1.45, 1.45])
figure(FIG_MOCK / "fig_invalidation.png", "Missed and false invalidations", "漏失效与误失效")
paragraph(f"固定步数的两类错误同时存在：$k$越大漏失效越多（{miss_k[0]}→{miss_k[1]}→{miss_k[2]}），误失效越少"
          f"（{false_k[0]}→{false_k[1]}→{false_k[2]}），调节$k$只能在两者之间取舍。细粒度依赖失效漏失效为0，"
          f"误失效{aud(fine, 'false_invalidation')}次；粗粒度漏失效{aud(coarse, 'missed_invalidation')}次、"
          f"误失效{aud(coarse, 'false_invalidation')}次。典型案例如下：")
bullet([B("固定步数漏失效。"),
        f"{ex_k5_put['task_id']}第{ex_k5_put['step']}步执行{ex_k5_put['action']}，盘子从{where(ex_k5_put['cached'])}"
        f"变为{where(ex_k5_put['gold_now'])}；该条目生成于第{ex_k5_put['created_step']}步，仍在$k$=5的窗口内，"
        f"于是继续复用旧的位置描述。"], "①")
bullet([B("细粒度误失效。"),
        f"{ex_fine_grab['task_id']}第{ex_fine_grab['step']}步执行{ex_fine_grab['action']}，HOLDS_RH边出现使盘子的位置条目失效；"
        f"但实验包的gold不记录持有关系，被拿起的盘子仍标注为{where(ex_fine_grab['gold_now'])}，所以这次重算相对gold记为误失效。"
        f"同理，第{ex_fine_walk['step']}步角色拿着盘子执行{ex_fine_walk['action']}，持有者位置变化使条目失效，gold仍为"
        f"{where(ex_fine_walk['gold_now'])}。细粒度的{aud(fine, 'false_invalidation')}次误失效全部属于这两类，"
        f"按指导书要求依赖必须覆盖抓取关系，这是有意保留的代价。"], "②")
bullet([B("粗粒度漏失效。"),
        f"{ex_coarse_grab['task_id']}第{ex_coarse_grab['step']}步在同一房间内执行{ex_coarse_grab['action']}，盘子从"
        f"{where(ex_coarse_grab['cached'])}变为{where(ex_coarse_grab['gold_now'])}，房间成员没有变化，条目未失效；"
        f"{ex_coarse_open['task_id']}第{ex_coarse_open['step']}步执行{ex_coarse_open['action']}，状态变化在房间层面不可见，"
        f"摘要继续被复用。"], "③")
bullet([B("粗粒度误失效。"),
        f"{ex_coarse_walk['task_id']}第{ex_coarse_walk['step']}步角色执行{ex_coarse_walk['action']}，角色进出房间改变了两个"
        f"房间的成员，依赖这两个房间的条目全部失效，而它们的答案并未改变。"], "④")

heading("4.6 依赖粒度的影响", 2)
rows = []
for name, l, src in [("细粒度", fine, None), ("细粒度＋状态token（消融）", None, ABL), ("粗粒度（按房间）", coarse, None)]:
    if src is None:
        bk, c = M[l]["by_kind"], AUD[l]
        rows.append([name, bk["location"]["calls"], bk["summary"]["calls"], c["missed_invalidation"]["location"],
                     c["missed_invalidation"]["summary"], c["false_invalidation"]["location"], c["false_invalidation"]["summary"]])
    else:
        c = src["counts"]
        rows.append([name, "—", "—", c["missed_invalidation"]["location"], c["missed_invalidation"]["summary"],
                     c["false_invalidation"]["location"], c["false_invalidation"]["summary"]])
paragraph(f"粗粒度只在房间成员变化时失效，总调用比细粒度少{calls[fine] - calls[coarse]}次，代价是"
          f"{aud(coarse, 'missed_invalidation')}次漏失效：位置描述漏掉同一房间内的拿起、放下和换容器，摘要漏掉开关等状态变化。"
          f"同时粗粒度的误失效（{aud(coarse, 'false_invalidation')}次）反而多于细粒度，主要来自角色走动使整个房间的条目失效。"
          f"细粒度把依赖限定在与答案有关的节点和边上，同时降低了两类错误。消融结果说明粒度不是越细越好的单一方向，而是要与"
          f"答案的内容对齐：位置依赖多纳入与答案无关的状态token后，误失效从{aud(fine, 'false_invalidation')}次增加到"
          f"{ABL['counts']['false_invalidation']['total']}次，调用从{calls[fine]}次增加到{ABL['llm_calls']}次，漏失效不变。")
table("Effect of dependency granularity by request type (mock)", "依赖粒度的影响（按请求类型，Mock）",
      ["粒度", "位置调用", "摘要调用", "位置漏失效", "摘要漏失效", "位置误失效", "摘要误失效"],
      rows, widths=[4.0, 1.9, 1.9, 2.1, 2.1, 2.1, 2.1], wide=True)
figure(FIG_MOCK / "fig_granularity.png", "Fine versus coarse dependencies by request type", "细、粗粒度按请求类型的比较")

heading("4.7 模型答案质量与换模型对照", 2)
ex7 = A7["examples"]
ex = ET7n["examples"]
n_loc_err = A7["accuracy"]["location"]["total"] - A7["accuracy"]["location"]["correct"]
n_sum_err = A7["accuracy"]["summary"]["total"] - A7["accuracy"]["summary"]["correct"]
paragraph(f"Qwen2.5-7B在无缓存时位置描述错{n_loc_err}次、摘要错{n_sum_err}次。摘要的错误按字段计分为四类："
          f"多写容器{etype(ET7n, 'extra_container')}处，如gold为“{ex['extra_container']['gold']}”，模型回答"
          f"“{ex['extra_container']['model']}”；实例混淆{etype(ET7n, 'wrong_room')}处，全部是书——书有两个实例，gold描述id较小的一个，"
          f"书的{wf7['summary.book']}处错误中有{etype(ET7n, 'wrong_room', 'book')}处描述的是另一个实例"
          f"（如“{ex['wrong_room']['model']}”，gold为“{ex['wrong_room']['gold']}”）；漏写状态{etype(ET7n, 'missing_state')}处，"
          f"如“{ex['missing_state']['model']}”（gold为“{ex['missing_state']['gold']}”）；写错或编造状态{etype(ET7n, 'wrong_state')}处。"
          f"位置描述的错误主要是编造容器（gold无容器时回答“{ex['location.container']['model']}”）。qwen3.6-35b-a3b的{A35['wrong_fields']['location.room']}次房间错误"
          f"全部发生在物体被角色持有时：角色拿着物体走到别的房间后，模型报告新房间，而gold仍是原房间。")
table("Answer accuracy without caching", "无缓存时模型答案的正确率",
      ["模型", "位置描述", "环境摘要", "主要错误字段"],
      [["Qwen2.5-7B-Instruct", pct(acc7["location"]), pct(acc7["summary"]),
        "、".join(f"{k} {v}" for k, v in list(wf7.items())[:4])],
       ["qwen3.6-35b-a3b", pct(acc35["location"]), pct(acc35["summary"]),
        "、".join(f"{k} {v}" for k, v in list(A35["wrong_fields"].items())[:3])]],
      widths=[3.6, 2.0, 2.0, 7.4], wide=True)
paragraph(f"换用qwen3.6-35b-a3b后，六组策略的调用次数与7B完全相同，细粒度的错误复用降到{R[fine]['stale_reuse']}次"
          f"（{pct(R[fine]['stale_reuse_rate'])}），推理耗时从{lat35['none_fine']:.1f} s降到{lat35[fine]:.1f} s"
          f"（减少{pct(lat_red35)}）。策略之间的相对关系在两个模型上一致，说明缓存结论不依赖具体模型。")

heading("4.8 推理耗时", 2)
figure(FIG_7B / "fig_latency.png", "Total LLM latency (Qwen2.5-7B-Instruct)", "模型推理总耗时（Qwen2.5-7B-Instruct）")
paragraph(f"推理耗时为API调用的往返时间，包含网络与平台排队。Qwen2.5-7B各组的平均单次耗时在"
          f"{min(per7.values()):.2f}～{max(per7.values()):.2f} s之间波动（表3），受平台负载影响较大：固定步数$k$=10调用最少，"
          f"总耗时（{lat7['fixed-k10_fine']:.1f} s）却高于$k$=5（{lat7['fixed-k5_fine']:.1f} s）。因此本文以模型调用次数作为"
          f"开销的主要依据，耗时作为参考。百炼上qwen3.6-35b-a3b的单次耗时稳定在"
          f"{min(R[l]['llm_latency_avg'] for l in ORDER):.2f}～{max(R[l]['llm_latency_avg'] for l in ORDER):.2f} s，"
          f"总耗时与调用次数基本成正比。")

heading("4.9 局限", 2)
for i, text in enumerate([
        "实验包的gold不记录持有关系，被拿起和携带的物体仍按原位置标注，使细粒度的部分合理失效被记为误失效，也使部分正确的模型"
        "回答被判错；",
        "状态轨迹由实验包生成器按VirtualHome语义生成，未在VirtualHome模拟器或Watch-And-Help录制数据上验证；",
        "真实模型结果各为一轮运行，API调用的耗时包含网络因素；",
        "主实验平台与对照平台不同，两组耗时不能直接比较。"], 1):
    paragraph(f"{i}) {text}")

# ---------------------------------------------------------------- 5 conclusion
heading("5 结论", 1)
paragraph(f"本文在实验包框架上补全了依赖提取、失效判定、固定步数过期和语义等价判定，修正了粗粒度起点实现不会失效的问题，"
          f"在全部{D60['tasks_used']}个任务上比较了三类缓存策略。基于状态变化的细粒度依赖失效在不产生漏失效的前提下把模型调用"
          f"减少{pct(red[fine])}；固定步数过期无论$k$取何值都同时存在漏失效与误失效；按房间的粗粒度调用更少，但会漏掉同一房间内"
          f"的移动与状态变化。真实模型下，错误复用应区分缓存过期和模型答错：前者由缓存策略决定，细粒度为0；后者由模型能力决定，"
          f"换用更强的模型后显著减少。")
paragraph("未来的工作包括3个方面：在gold中加入持有关系，使位置描述的评测与依赖设计一致；按请求类型或物体类别自适应地选择依赖"
          "粒度；在VirtualHome模拟器或Watch-And-Help数据上生成更长、更复杂的轨迹验证结论。")

paragraph([B("作者贡献声明："),
           "张恒基（队长）负责模型接入与评测，包括语义等价判定（judge.py）、提示设计、真实模型接入与运行、答案正确率与"
           "错误复用成因分析、推理耗时分析；尹浩铭负责缓存与失效判定，包括细、粗粒度依赖提取（dependency.py）、失效判定与"
           f"固定步数过期、{D60['tasks_used']}任务划分、Mock实验、与参考结果对齐、失效审计、粒度分析与消融。两人共同完成"
           "背景与相关技术、结论和汇报材料。"], before=6)

paragraph([("参 考 文 献", {"bold": True})], indent=False, before=6, after=2, keep=True, style="Normal")
refs = [
    "Puig X, Ra K, Boben M, et al. VirtualHome: Simulating household activities via programs[C]//Proc of the IEEE Conf on "
    "Computer Vision and Pattern Recognition. Piscataway, NJ: IEEE, 2018: 8494-8502",
    "Puig X, Shu T, Li S, et al. Watch-And-Help: A challenge for social perception and human-AI collaboration[C]//Proc of "
    "the 9th Int Conf on Learning Representations. 2021",
    "Yao S, Zhao J, Yu D, et al. ReAct: Synergizing reasoning and acting in language models[C]//Proc of the 11th Int Conf "
    "on Learning Representations. 2023",
    "Xi Z, Chen W, Guo X, et al. The rise and potential of large language model based agents: A survey[J]. arXiv preprint "
    "arXiv:2309.07864, 2023",
    "Gim S, et al. Cache me if you can: Leveraging caching for efficient language model agents[C]//Findings of the "
    "Association for Computational Linguistics: ACL 2024. 2024",
    "Qwen Team. Qwen2.5 technical report[J]. arXiv preprint arXiv:2412.15115, 2024",
]
for i, r in enumerate(refs, 1):
    p = paragraph(f"[{i}] {r}", indent=False, size=7.5, style="列出段落")
    snap = OxmlElement("w:snapToGrid")
    snap.set(qn("w:val"), "0")
    p._p.pPr.find(qn("w:spacing")).addprevious(snap)
    p.paragraph_format.left_indent = Pt(15)
    p.paragraph_format.first_line_indent = Pt(-15)
    ind = p._p.pPr.ind
    for k in ("firstLineChars", "firstLine"):
        ind.attrib.pop(qn(f"w:{k}"), None)
    ind.set(qn("w:firstLineChars"), "0")
    ind.set(qn("w:hanging"), "300")

set_cols(FINAL_SECT, CUR_COLS[0])
doc.save(sys.argv[3])
print("saved", sys.argv[3], "figures", FIG_NO[0], "tables", TAB_NO[0])
