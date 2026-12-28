"""CLI grammar and help share the same option definitions."""

from __future__ import annotations

import argparse
from dataclasses import fields
from enum import Enum
from typing import Any, get_args, get_type_hints

from divicast.birth_chart import BirthChartRules, RelationScope
from divicast.sixline import SixLineRules

from .views import QueryError

PROG = "divination-chart-cli"
COMMANDS = {
    "bazi": "八字原局、大运、指定时点与流年",
    "liuyao": "六爻起卦与排盘",
    "show": "查看已保存的标准报告，不重新计算",
    "schema": "查看输入和输出的字段结构",
}
EXAMPLES = {
    "": [
        "bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai",
        "liuyao --at now --random coins --save chart.json",
        "show chart.json --line 2",
    ],
    "bazi": [
        "bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --at now",
        """bazi --from-replay '{"birth":{"at":"1995-08-15T14:30","gender":"male","timezone":"Asia/Shanghai"}}' --flow-years 2022 2026-2029""",
    ],
    "liuyao": [
        "liuyao --at now --random coins --line 2",
        "liuyao --at 2026-07-19T16:30 --timezone Asia/Shanghai --coin-counts 3 2 1 0 3 2 --coin-side text",
        "liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人",
    ],
    "show": [
        "show chart.json --list",
        "show birth.json --select natal.pillars natal.roots",
        "show chart.json --line 2",
    ],
    "schema": [
        "schema bazi --kind input",
        "schema liuyao --section lines",
        "schema bazi --kind report --section natal.shensha",
        "schema bazi --kind report --full",
    ],
}
NOTES = {
    "": [
        "排盘默认返回 Core 和 replay。单盘用 --full 取完整报告，--save FILE 可同时存档。",
        "使用 <command> --help 查看参数。",
    ],
    "bazi": [
        "默认仅原局。--from-replay 后加新查询参数会替换上次查询。真太阳时需时区和经度。",
        "--flow-year 与 --flow-years 互斥。多年份只做比较，不写单盘存档。",
    ],
    "liuyao": [
        "起卦须指定一种方法和时间依据。--from-replay 可另选 --yongshen，不能重摇。",
        "--moving 和 --variant 互斥，均需 --origin。时间起卦须指定 --at。",
    ],
    "show": ["FILE 为完整报告，- 读 stdin。仅查看已经计算的章节。"],
    "schema": ["默认查 Core。查完整报告用 --kind report。数组省略下标，如 lines.origin。"],
}
_RULES = {
    "day_rollover": "日柱换日时刻 00:00 | 23:00",
    "luck_start_method": "起运折算",
    "minor_fortune": "小运取法",
    "life_stage": "十二长生",
    "month_commander": "分日司令",
    "season": "旺相休囚死",
    "minggong": "命宫",
    "minggua": "命卦",
    "taiyuan": "胎元",
    "tianyi": "天乙贵人",
    "sanqi": "三奇贵人",
    "yangren": "阳刃",
    "earth_growth": "土长生",
}
_MEANING = {
    "off": "关闭",
    "00:00": "零点",
    "23:00": "子初",
    "tyme_seconds": "按秒折算",
    "traditional_double_hours": "传统日期与时辰差",
    "lunar_minutes": "按完整分钟数折算",
    "child_limit": "按表龄推时柱",
    "hour_pillar": "按立春年推时柱",
    "fixed_start": "男丙寅顺、女壬申逆",
    "ten_stems": "十干阳顺阴逆",
    "five_elements": "五行顺行、水土同宫",
    "san_ming_tong_hui": "三命通会",
    "zi_ping_zhen_quan_ping_zhu": "子平真诠评注",
    "four_seasons": "四季主令",
    "earth_last_18_days": "季末十八日土旺",
    "eightchar_own_sign": "Tyme 命宫干支",
    "month_hour_simple": "农历月与时支简法",
    "bazhai": "按农历年",
    "bazhai_lichun": "按立春年",
    "month_pillar": "按月柱推算",
    "before_300_days": "按出生前 300 历日推算",
    "geng_chou_wei": "庚日丑未",
    "geng_yin_wu": "庚日寅午",
    "ordered_or_reversed": "允许顺逆和隔柱",
    "consecutive_forward": "仅连续顺排",
    "diwang": "帝旺法",
    "after_lu": "禄位顺推一支",
    "water": "水土同宫，长生于申",
    "fire": "火土同宫，长生于寅",
    "major": "大运",
    "flow_year": "流年",
    "flow_month": "流月",
    "flow_day": "流日",
    "flow_hour": "流时",
    "text": "字面，9 减枚数",
    "back": "背面，6 加枚数",
    "meihua": "东八区农历梅花",
    "gregorian": "公历年月日时分",
    "coins": "三枚公平硬币",
    "yarrow": "蓍草三变",
    "civil": "当地民用",
    "apparent_solar": "真太阳时",
    "male": "男",
    "female": "女",
    "input": "请求",
    "report": "完整报告",
    "core": "精简视图",
}
_DETAILS = {
    "birth": "至少精确到分钟。当地钟表时间配合 --timezone 使用，由程序处理历史夏令时。已换算的排盘时间可省略时区。",
    "at": "YYYY-MM-DDTHH:MM[:SS]。now 使用当前瞬间，无时区时按 UTC+8 读取。带偏移时间须指定 --timezone。",
    "timezone": "如 Asia/Shanghai。按 UTC+8 瞬间判交节。八字 --at 无偏移时按出生地解释，重复时刻须给偏移。",
    "day_hour_basis": "真太阳时须指定 --timezone、--longitude 并安装 solar-time 扩展。",
    "fold": "仅限夏令时回拨造成歧义的无偏移出生或起卦时间，0 第一次，1 第二次。",
    "flow_year": "立春至次年立春，含交运分段和十二节月。不得早于出生立春年，最大 9998。",
    "flow_years": "范围含首尾，去重升序，保留交运分段。多年份不写存档，用 --full --select periods.months 查节月。",
    "lines": "恰好六个整数。6 老阴动、7 少阳静、8 少阴静、9 老阳动。",
    "coin_counts": "初爻到上爻，必须声明计数面。字面数 3 2 1 0 3 2 等价于爻值 6 7 8 9 6 7。",
    "origin": "简体短名或全名。单独指定为静卦，--moving 明动位置从 1 开始。",
    "random": "明确请求时才使用。--section 查盘面字段时返回 path、value 和 replay。追问时复用六值，勿重摇。",
    "time_method": "使用 --at 取数起卦，不能和月日记录或外部四柱组合。",
    "numbers": "前两数定上下卦，和定动位。第三数单独定动位，与 --add-hour 互斥。",
    "add_hour": "只配合两数起卦，须有时柱。",
    "month_day": "仅用月支和日柱，不补时间。与 --at、--pillars、时区、时间起卦和报数加时互斥。",
    "pillars": "要求明确的无时区 --at 作为记录时间。年月日时四柱采用给定干支，不能用时间起卦。",
    "yongshen": "element:木 或 origin:3、transformed:1、hidden:2。爻位从 1 起，化爻或伏神必须实际存在。",
    "input": "只接受请求 JSON，不接受报告。可以搭配输出选项。请求格式见 schema <盘种> --kind input。",
    "from_replay": "只传 replay 的值。对象内的时间和卦象须已确定，不能覆盖起盘依据和规则。",
    "select": "从 Core 选取字段，保留顺序、空数组和 null。",
    "save": "保存本次完整标准报告，不覆盖已有文件，不向 stdout 混入路径提示。",
    "section": "取完整报告的一个值，数组下标从 0 开始。排盘时 --section replay 可单独取重放请求。",
    "analysis": "不影响排盘事实。评分是可选参考，格局是本库规则筛选出的候选。",
    "coin_side": "只与 --coin-counts 一起使用。未知计数面时先核对原始记录。",
    "moving": "需 --origin，与 --variant 互斥。初爻为 1，上爻为 6。",
    "variant": "需 --origin，与 --moving 互斥。按本卦和之卦逐位还原动静。",
    "help": "在命令后加 --help 参数名可单查，--help --all 展开所有说明。",
    "line": "一次取一个爻位。返回 line 和 change，静爻的 change 为 null。",
    "full": "返回标准报告，或与 --select 组合从完整数据取字段。",
}


class Parser(argparse.ArgumentParser):
    def __init__(self, **kwargs: Any):
        super().__init__(
            prog=kwargs.pop("prog", PROG),
            allow_abbrev=False,
            add_help=False,
            argument_default=argparse.SUPPRESS,
            **kwargs,
        )
        self.defaults_for_help: dict[str, Any] = {}

    def error(self, message: str):
        raise QueryError("INVALID_ARGUMENT", message)


def _rules(p: Parser, model: type) -> None:
    group = p.add_argument_group("Rules")
    hints = get_type_hints(model)
    for f in fields(model):
        typ = hints[f.name]
        arms = get_args(typ) or (typ,)
        enum = next(t for t in arms if isinstance(t, type) and issubclass(t, Enum))
        values = [item.value for item in enum]
        if type(None) in arms:
            values.append("off")
        p.defaults_for_help[f.name] = f.default.value if f.default is not None else "off"
        group.add_argument(
            "--" + f.name.replace("_", "-"), choices=values, metavar="value", help=_RULES[f.name]
        )


def parser(command: str) -> Parser:
    p = Parser(prog=f"{PROG} {command}".strip())
    if not command:
        p.add_argument("-V", "--version", action="store_true", help="显示 CLI、库与报告版本")
    elif command == "bazi":
        g = p.add_argument_group("Input")
        g.add_argument("--birth", metavar="datetime", help="出生时间 YYYY-MM-DDTHH:MM[:SS]")
        g.add_argument("--gender", choices=["male", "female"], metavar="gender", help="性别 male | female")
        q = p.add_argument_group("Query")
        q.add_argument("--at", metavar="time", help="指定时点或 now，省略不查流运")
        q.add_argument("--cycles", metavar="n", type=int, help="前 N 步大运，正整数")
        q.add_argument("--flow-year", metavar="year", type=int, help="完整立春流年及十二节月")
        q.add_argument("--flow-years", metavar="years...", nargs="+", help="多流年比较，如 2017 2025-2030")
        q.add_argument(
            "--relations-through",
            choices=[v.value for v in get_args(RelationScope)],
            metavar="level",
            help="动态关系截止层级，需 --at",
        )
        q.add_argument("--analysis", action="store_true", help="附加启发式分析，默认关闭")
        p.defaults_for_help["relations_through"] = "flow_month"
    elif command == "liuyao":
        g = p.add_argument_group("Casting")
        g.add_argument("--lines", nargs=6, type=int, metavar="6 values", help="六个标准爻值 6–9，初到上")
        g.add_argument(
            "--coin-counts", nargs=6, type=int, metavar="6 counts", help="铜钱计数 0–3，需 --coin-side"
        )
        g.add_argument("--coin-side", choices=["text", "back"], metavar="side", help="text 字面 | back 背面")
        g.add_argument("--origin", metavar="name", help="本卦，单独使用为静卦")
        g.add_argument("--moving", nargs="+", type=int, metavar="positions...", help="明动爻位 1–6，不重复")
        g.add_argument("--variant", metavar="name", help="指定之卦")
        g.add_argument("--numbers", nargs="+", type=int, metavar="n...", help="两个或三个正整数")
        g.add_argument("--add-hour", action="store_true", help="两数起卦加时支序数，须有时柱")
        g.add_argument(
            "--time-method",
            choices=["meihua", "gregorian"],
            metavar="method",
            help="时间起卦 meihua | gregorian",
        )
        g.add_argument(
            "--random",
            choices=["coins", "yarrow"],
            metavar="method",
            help="随机起卦 coins | yarrow，局部结果附 replay",
        )
        g.add_argument("--yongshen", metavar="selector", help="显式取用，如 origin:3、hidden:2")
    elif command == "show":
        p.add_argument("file", nargs="?", metavar="FILE", help="标准报告文件，- 读 stdin")
        p.add_argument("--list", action="store_true", help="列出已计算章节和部分详情入口")
    elif command == "schema":
        p.add_argument(
            "system", nargs="?", choices=["bazi", "liuyao"], metavar="SYSTEM", help="bazi | liuyao"
        )
        p.add_argument(
            "--kind", choices=["input", "core", "report"], metavar="kind", help="input | core | report"
        )
        p.defaults_for_help["kind"] = "core"
    if command in ("bazi", "liuyao"):
        g.add_argument("--input", metavar="file", help="改从 JSON 请求读取，- 读 stdin")
        g.add_argument("--from-replay", metavar="json", help="复用上次的 replay 对象，- 读 stdin")
        t = p.add_argument_group("Time")
        if command == "liuyao":
            t.add_argument("--at", metavar="time", help="起卦时间 YYYY-MM-DDTHH:MM[:SS] 或 now")
            t.add_argument("--month-day", nargs=2, metavar="month day", help="月日古例，如 卯 丙辰")
            t.add_argument("--pillars", nargs=4, metavar="4 pillars", help="指定四柱，需明确记录时间 --at")
        t.add_argument("--timezone", metavar="zone", help="当地 IANA 时区，省略时直接用输入时间排盘")
        t.add_argument("--longitude", metavar="degree", type=float, help="经度 -180 至 180，东经为正")
        t.add_argument(
            "--day-hour-basis",
            choices=["civil", "apparent_solar"],
            metavar="method",
            help="civil | apparent_solar",
        )
        t.add_argument(
            "--fold", type=int, choices=[0, 1], metavar="0|1", help="重复当地时刻，0 首次，1 第二次"
        )
        p.defaults_for_help["day_hour_basis"] = "civil"
        _rules(p, BirthChartRules if command == "bazi" else SixLineRules)
    if command:
        output = p.add_argument_group("Output")
        output.add_argument(
            "--full",
            action="store_true",
            help="完整 JSON Schema" if command == "schema" else "完整标准报告，默认精简",
        )
        example_path = {"liuyao": "relations.pairs", "schema": "natal.pillars.month"}.get(
            command, "natal.shensha"
        )
        output.add_argument("--section", metavar="path", help=f"选择字段或章节，如 {example_path}")
        if command != "schema":
            output.add_argument(
                "--select", nargs="+", metavar="paths...", help="保留层级，数组省略下标。加 --full 取详情"
            )
        if command in ("liuyao", "show"):
            output.add_argument(
                "--line", metavar="n", type=int, choices=range(1, 7), help="取第 N 爻和实际动化，初爻为 1"
            )
        if command in ("bazi", "liuyao"):
            output.add_argument("--save", metavar="file", help="同时保存完整报告，不覆盖")
        output.add_argument("--pretty", action="store_true", help="缩进输出 JSON")
    p.add_argument("-h", "--help", nargs="?", const="", metavar="option", help="命令帮助或单参数说明")
    p.add_argument("--all", action="store_true", help="配合 --help 展开参数取值和约束")
    p.add_argument("--json", action="store_true", help="配合 --help 输出机器可读帮助")
    return p


def help_data(p: Parser, command: str, topic: str = "", expanded: bool = False) -> dict[str, Any]:
    if topic:
        expanded = True
        topic = topic.lstrip("-").replace("-", "_")
    usage = {
        "": "<command> [options]",
        "show": "FILE [options]",
        "schema": "<bazi|liuyao> [options]",
        "bazi": "(--birth TIME --gender GENDER | --input FILE | --from-replay JSON) [options]",
        "liuyao": "(<时间依据> <起卦方式> | --input FILE | --from-replay JSON) [options]",
    }
    info: dict[str, Any] = {
        "usage": f"{p.prog} {usage[command]}",
        "description": COMMANDS.get(command, "八字、六爻排盘，输出结构化 JSON。"),
    }
    if not command:
        info["commands"] = COMMANDS
    options = []
    for group in p._action_groups:
        for a in group._group_actions:
            if topic and a.dest != topic:
                continue
            key = a.dest
            spec: dict[str, Any] = {
                "group": (group.title or "Options").title(),
                "flags": a.option_strings or [a.metavar],
                "description": a.help,
            }
            spec["type"] = "flag" if a.nargs == 0 else "string"
            if a.type is int:
                spec["type"] = "integer"
            elif a.type is float:
                spec["type"] = "number"
            spec["required"] = not a.option_strings
            if key in ("birth", "gender"):
                spec["required_unless"] = ["--input", "--from-replay"]
            if a.metavar and a.option_strings:
                spec["value"] = a.metavar
            if a.choices is not None:
                spec["choices"] = list(a.choices)
                if expanded:
                    spec["choice_help"] = {v: _MEANING[v] for v in a.choices if v in _MEANING}
            if a.nargs == 0:
                spec["default"] = False
            if key in p.defaults_for_help:
                spec["default"] = p.defaults_for_help[key]
            if a.nargs in (6, 4, 2, "+"):
                spec["nargs"] = a.nargs
            if expanded and key in _DETAILS:
                spec["note"] = _DETAILS[key]
                if command == "schema" and key == "full":
                    spec["note"] = "返回所选模型或字段的 JSON Schema。"
                if command == "schema" and key == "section":
                    spec["note"] = (
                        "数组直接接子字段，如 lines.origin。查起卦输入用 --kind input --section casting.coin_counts。"
                    )
                if command == "liuyao" and key == "timezone":
                    spec["note"] = "例如 Asia/Shanghai。按 UTC+8 瞬间判交节。"
                if key == "select":
                    spec["note"] += (
                        "例如 periods.annual.year periods.annual.pillar.ganzhi。"
                        if command == "bazi"
                        else "例如 lines.position lines.origin.ganzhi。"
                    )
                if command in ("bazi", "liuyao") and key in ("select", "section"):
                    spec["note"] += "replay 只能整体选取。"
                if key == "from_replay":
                    spec["note"] += (
                        "加 --at、--cycles、--flow-year 等会整体替换原查询。"
                        if command == "bazi"
                        else "可用 --yongshen 重新取用。"
                    )
            options.append(spec)
    if not options:
        raise QueryError("UNKNOWN_OPTION", "没有这个参数的帮助", topic)
    info["options"] = options
    if command == "liuyao" and not topic:
        info["requirements"] = [
            {
                "one_of": ["--lines", "--coin-counts", "--origin", "--numbers", "--time-method", "--random"],
                "unless": ["--input", "--from-replay"],
            },
            {"one_of": ["--at", "--month-day"], "unless": ["--input", "--from-replay"]},
            {"together": ["--coin-counts", "--coin-side"]},
            {"mutually_exclusive": ["--variant", "--moving"]},
        ]
    elif command == "bazi" and not topic:
        info["requirements"] = [
            {"required": ["--birth", "--gender"], "unless": ["--input", "--from-replay"]},
            {"mutually_exclusive": ["--flow-year", "--flow-years"]},
            {"mutually_exclusive": ["--flow-years", "--save"]},
            {"if": "--flow-years", "with_any": ["--full"], "requires": ["--select"]},
            {"if": "--relations-through", "requires": ["--at"]},
        ]
    if not topic and command in ("bazi", "liuyao", "show"):
        requirements = info.setdefault("requirements", [])
        modes = ["--section", "--select"]
        if command != "bazi":
            modes.append("--line")
        if command == "show":
            modes.append("--list")
        else:
            requirements.append({"mutually_exclusive": ["--input", "--from-replay"]})
        requirements.append({"mutually_exclusive": modes})
        requirements.append({"mutually_exclusive": ["--full", *[x for x in modes if x != "--select"]]})
    if not topic:
        info.update(notes=NOTES[command], examples=[f"{PROG} {e}" for e in EXAMPLES[command]])
    return info


def format_help(info: dict[str, Any], expanded: bool) -> str:
    rows = [f"Usage: {info['usage']}", "", info["description"]]
    if info.get("commands"):
        rows.extend(["", "Commands:"])
        rows.extend(f"  {name:<27} {desc}" for name, desc in info["commands"].items())
    last = None
    for option in info["options"]:
        if option["group"] != last:
            last = option["group"]
            rows.extend(["", last + ":"])
        flags = ", ".join(option["flags"])
        if "value" in option:
            flags += " [option]" if "--help" in option["flags"] else f" <{option['value']}>"
        desc = option["description"]
        if "default" in option and option["type"] != "flag":
            desc += f" (默认 {option['default']})"
        rows.append(f"  {flags:<27} {desc}")
        if expanded:
            if option.get("note"):
                rows.append("      " + option["note"])
            for val in option.get("choices", []):
                rows.append(f"      {val!s:<26} {_MEANING.get(val, '')}".rstrip())
    for title in ("notes", "examples"):
        if info.get(title):
            rows.extend(["", title.title() + ":"])
            rows.extend("  " + s for s in info[title])
    return "\n".join(rows)
