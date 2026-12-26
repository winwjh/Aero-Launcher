# -*- coding: utf-8 -*-
"""报错自动分析：结构化解析 Minecraft 崩溃报告 + 按证据位置打分选最可能原因。

- analyze(text, ctx=None) -> dict 或 None
  返回 {"rule_id", "title", "reason", "tips", "hit", "evidence", "summary",
        "actions", "score", "parsed"}
  title / reason / tips / summary 均为中文原文，展示层统一过 tr() 翻译。
- ctx 可选，携带当前版本上下文：{"vid", "mc", "loader", "java_major", "ram", "mods"}
  有上下文时能给出更准的结论（例如 Java 版本当前是多少、需要多少）和一键修复动作。
- 规则按「证据位置权重」打分，取最高分，而不是命中第一条就返回：
  crash-report 的 Description / Caused by 权重最高，普通日志行次之，
  堆栈帧（"    at ..."）几乎不计分——堆栈里随便一个词不该盖过真正的报错。
- 兼容旧接口：RULES、analyze(text)、key_line(text) 均保留。
"""
import re

__all__ = ["RULES", "analyze", "key_line", "parse_crash"]


def _r(rule_id, keys, title, reason, tips, actions=None, weight=0):
    if isinstance(actions, str):
        actions = [actions]
    return {"id": rule_id, "keys": keys, "title": title, "reason": reason,
            "tips": tips, "actions": list(actions or []), "weight": weight}


# ---------------------------------------------------------------- 规则库
# keys：正则列表（IGNORECASE），任一条命中即参与打分。
# weight：规则自身的基础分，越具体、越能直接定位问题的规则给越高。
RULES = [
    # 1. Java 版本不匹配
    _r("java_version", [
        r"unsupported\s+class\s+file\s+major\s+version", r"unsupportedclassversionerror",
        r"has\s+been\s+compiled\s+by\s+a\s+more\s+recent\s+version", r"bad\s+class\s+file",
        r"class\s+file\s+version\s+\d+\.\d+",
    ], "Java 版本不匹配",
       "这个版本的游戏需要另一个大版本的 Java（1.16.5 及以前用 Java 8，1.17 用 Java 16/17，"
       "1.20.5 及以上用 Java 21），当前用的 Java 跑不动它。",
       ["打开「设置」页，把 Java 路径清空让启动器自动选择合适的 Java",
        "没装的话启动器会自动下载对应版本的 Java，下载完再启动一次",
        "也可以在下方点「自动选 Java」，然后重新启动游戏"], "java_version", 12),

    # 2. 找不到 Java
    _r("java_missing", [
        r"java\w*\s+(is\s+not|was\s+not|could\s+not\s+be)\s+(found|located|installed)",
        r"(找不到|没有找到|未找到).{0,12}(java|虚拟机)",
        r"java\.exe.{0,20}(not\s+exist|不存在)", r"no\s+java\s+runtime",
        r"jvm\s+not\s+found", r"error\s+opening\s+java",
    ], "没找到可用的 Java",
       "机器上没有能用来跑这个版本的游戏的 Java，或者设置里填的 Java 路径已经失效（比如被删掉或移动了）。",
       ["打开「设置」页，把 Java 路径清空，启动器会自动选一个能用的",
        "如果列表是空的，启动器会自动下载合适的 Java 运行时",
        "也可以在下方点「自动选 Java」"], "java_auto", 10),

    # 3. 资源 / 贴图文件缺失或损坏（含新版游戏 assets 索引、对象、纹理）
    _r("assets", [
        r"missing\s+(or\s+invalid\s+)?(texture|asset|resource|sound|font)",
        r"texture.{0,30}(missing|not\s+found|failed\s+to\s+load|could\s+not\s+be\s+found)",
        r"(failed|cannot|unable|could\s+not)\s+to\s+(load|read|find|open).{0,40}(texture|asset|resource|index|object)",
        r"assets[/\\](indexes|objects|minecraft)[/\\]",
        r"missingtexture|missing\s+resourcepack|invalid\s+texture",
        r"no\s+such\s+file.{0,60}(assets|textures?|indexes|objects)",
        r"资源(文件)?(缺失|损坏|下载不全)|贴图(缺失|损坏|加载失败)",
    ], "游戏资源文件缺失或损坏",
       "游戏用到的贴图、声音或资源索引没有下全，或者本地缓存损坏了。常见于下载中断、"
       "换了目录/版本后沿用了旧缓存，或新版本资源还没拉完就启动。",
       ["点下方「重下资源文件」，启动器会清掉这份版本的资源索引和对象缓存，下次启动自动重下",
        "重下完再启动一次游戏，不用删存档和模组",
        "如果只在某个整合包里出现，检查是不是自带资源包缺文件"], "fix_assets", 14),

    # 4. 版本 jar / 运行库缺失
    _r("libraries", [
        r"missing\s+librar", r"librar\w*.{0,40}(not\s+found|missing|failed\s+to\s+load|corrupt)",
        r"no\s+such\s+file.{0,60}\.jar", r"could\s+not\s+find\s+main\s+class",
        r"classnotfoundexception", r"noclassdeffounderror",
        r"failed\s+to\s+load\s+library",
    ], "游戏运行库或版本 jar 缺失",
       "启动游戏需要的版本 jar 或依赖库（如 LWJGL、游戏主类）不在正确位置，"
       "多半是版本文件没下全、下载中断，或安装加载器时没装完整。",
       ["点下方「重下资源文件」，把这份版本的 json、jar 和库一起补齐",
        "如果用了 Forge / Fabric，也可以在版本管理里重装一次加载器",
        "别手动往版本目录里拷 jar，容易版本对不上"], "fix_assets", 13),

    # 5. 缺少前置 Mod（能直接点出缺哪个）
    _r("missing_dep", [
        r"missing\s+or\s+unsupported\s+mandatory\s+dependencies",
        r"missing\s+mods?\b", r"mod\s+['\"]?[\w.-]+['\"]?\s+(is\s+)?missing",
        r"(requires?|depends?\s+on)\s+(mod\s+)?['\"]?[\w.-]+['\"]?",
        r"could\s+not\s+find\s+(required\s+)?(mod|dependency)",
        r"dependency\s+['\"]?[\w.-]+['\"]?\s+(not\s+found|missing)",
        r"缺少前置|依赖.{0,10}(缺失|未安装)",
    ], "缺前置 Mod",
       "装上的某个模组需要另一个前置模组才能工作，但那个前置没装（或版本不对）。"
       "这是模组崩溃最常见的原因，报错里通常会写出缺的是哪一个。",
       ["看下方的「定位到的关键点」，记下缺的前置模组名",
        "到「资源下载 → 模组」里搜这个名字，装对应游戏版本和加载器的版本",
        "装好后重启游戏；也可以在模组管理页点「检查依赖」一次看清全部缺项"], "install_mod", 16),

    # 6. Mod 加载失败 / 冲突 / 版本不匹配
    _r("mod_conflict", [
        r"mod\s+loading\s+has\s+failed", r"mixin\s+apply\s+failed",
        r"incompatible\s+mod", r"mod.{0,40}(incompatible|requires\s+minecraft|wrong\s+version)",
        r"duplicate\s+mod\s+id", r"invalid\s+mod\s+file", r"modloadingexception",
        r"fml\s*(modloading|fatal|error)", r"early\s+loading\s+error",
        r"模组.{0,16}(冲突|不兼容|不匹配|加载失败)",
    ], "模组冲突或版本不匹配",
       "模组加载失败：多半是模组和游戏版本、加载器（Forge / Fabric / NeoForge）对不上，"
       "或者两个模组改了同一处内容、装了重复版本。",
       ["看下方「定位到的关键点」里提到的模组名，先移掉它试启动",
        "确认模组是给当前游戏版本 + 当前加载器做的",
        "在模组管理页点「检查依赖」，可以一次看到缺失、冲突和重复项"], "open_mods", 12),

    # 7. 内存不足
    _r("oom", [
        r"outofmemoryerror", r"could\s+not\s+reserve\s+enough\s+space",
        r"cannot\s+(allocate|create)\s+(memory|space)", r"unable\s+to\s+allocate",
        r"java\s+heap\s+space", r"gc\s+overhead\s+limit\s+exceeded",
        r"内存不足|内存溢出",
    ], "内存不够用",
       "游戏或服务器申请内存失败了：要么分配的内存太小，要么机器上同时开的东西太多，物理内存不够。",
       ["跟着大模组包玩建议给 4～6 GB，原版 2 GB 就够；物理内存小的话反而要调低分配",
        "关掉浏览器、聊天软件等占内存的程序",
        "可在下方点「调整内存」，或到「设置」页改游戏内存后重启"], "fix_ram", 11),

    # 8. 存档 / 世界数据损坏
    _r("world", [
        r"corrupt(ed)?", r"failed\s+to\s+load\s+level", r"level\.dat",
        r"region\s+file", r"ticking\s+(entity|block)", r"exception\s+loading.{0,20}(level|world|region)",
        r"存档(损坏|损坏)|区块.{0,10}(损坏|错误)",
    ], "存档或区块数据损坏",
       "读取世界存档时出错：通常是上次游戏/服务器没保存完就被强退（断电、杀进程），"
       "损坏的那几个区块或实体读不出来。",
       ["先别覆盖：把存档文件夹整个复制一份备份",
        "损坏的多半是个别区块，进游戏删掉报错位置附近有问题的区块就能继续玩",
        "实在不行就从备份恢复旧存档"], "open_folder", 9),

    # 9. 显卡 / OpenGL
    _r("opengl", [
        r"opengl", r"pixel\s+format\s+not\s+accelerated", r"glx\s+error",
        r"could\s+not\s+create\s+(gl|opengl)\s+context", r"failed\s+to\s+create\s+window",
        r"lwjgl", r"显卡.{0,16}(驱动|不支持|失败)", r"driver\s+version", r"hwaccel",
    ], "显卡或驱动问题",
       "游戏初始化 3D 渲染失败了：显卡驱动太旧、不支持要求的 OpenGL 版本，或者机器在用核显跑 demanding 的版本。",
       ["更新显卡驱动到最新版（NVIDIA/AMD/Intel 官网下载）",
        "双显卡笔记本在显卡设置里强制游戏用独立显卡",
        "很老的核显跑不动新版本光影，可以把游戏版本降低或关掉光影"], None, 10),

    # 10. 端口被占用
    _r("port", [
        r"failed\s+to\s+bind\s+to\s+port", r"address\s+already\s+in\s+use",
        r"port\s+\d+.{0,20}(already|占用|in\s+use)", r"端口.{0,10}占用",
        r"bind\(\)\s+failed",
    ], "端口被占用了",
       "服务器要用的端口（默认 25565）已经开着一个程序——多半是之前没退干净的服务器进程还活着。",
       ["点「停止服务器」等它完全停下来，再重新启动",
        "关不掉就在任务管理器里结束所有 java.exe 进程",
        "还占用的话换个端口：编辑服务器的 server.properties 改 server-port"], None, 9),

    # 11. EULA 未同意
    _r("eula", [
        r"you\s+need\s+to\s+agree\s+to\s+the\s+eula",
        r"eula\.txt.{0,40}(eula\s*=\s*false|agree)", r"需要同意.{0,6}eula",
    ], "还没同意 EULA",
       "Minecraft 服务器第一次启动前必须同意官方的用户协议，现在的 eula.txt 还是 false，服务器会拒绝启动。",
       ["在「开服务器」页勾选「我已阅读并同意 EULA」再启动",
        "勾选后启动器会自动把 eula.txt 写成 true"], None, 10),

    # 12. 账户验证失败
    _r("session", [
        r"invalid\s+session", r"failed\s+to\s+verify\s+username", r"invalid\s+token",
        r"session\s+servers?\s+are\s+(down|unavailable)", r"会话无效", r"验证失败",
        r"invalid\s+profile", r"authentication\s+failed",
    ], "账户验证没通过",
       "进带正版验证的服务器时，启动器没能证明你的登录身份：离线账户进不了正版服务器，第三方/正版登录的令牌也可能过期了。",
       ["离线账户进不了开正版验证的服务器，这是正常限制，不是故障",
        "第三方/正版账户重新登录一次，刷新令牌后再进",
        "如果是自己的服务器，可以在服务器配置里关掉 online-mode"], None, 9),

    # 13. 网络连不上
    _r("network", [
        r"timed?\s*out", r"connection\s+(refused|reset|timed)", r"unknownhostexception",
        r"getaddrinfo\s+failed", r"sslhandshakeexception", r"failed\s+to\s+connect",
        r"unable\s+to\s+(resolve|connect)", r"网络(错误|异常|连接失败)", r"连接(超时|被拒绝|失败)",
    ], "网络连不上",
       "启动器访问下载源、登录服务或游戏服务器时连接失败了，可能是网络波动、代理/防火墙拦截，或目标服务暂时不可用。",
       ["检查网络是否正常，断了的话重连后再试",
        "用了代理/VPN 的话先关掉，或在设置里清空代理",
        "稍等几分钟再重试，多半是对方服务临时抽风"], None, 6),

    # 14. 下载失败（HTTP 状态码 / 校验）
    _r("download", [
        r"http\s*[45]\d\d", r"\b40[34]\b.{0,20}(下载|forbidden|not\s+found)",
        r"下载失败", r"download\s+failed", r"checksum.{0,20}(mismatch|不匹配)",
        r"sha[15].{0,30}(不匹配|mismatch)",
    ], "下载失败",
       "从下载源拉文件失败了：常见是下载源抽风、文件被删，或国内直连被墙导致超时/403。",
       ["直接重试一次，很多是临时抽风",
        "反复失败的话，换个网络环境（比如换热点）再试",
        "Java 下载会自动尝试多个国内镜像和官方源"], "fix_assets", 8),

    # 15. 磁盘满了
    _r("disk", [
        r"no\s+space\s+left\s+on\s+device", r"磁盘空间不足",
        r"insufficient\s+disk\s+space", r"disk\s+full",
    ], "磁盘满了",
       "游戏目录所在硬盘没有剩余空间了，存档、下载或世界生成写不进去。",
       ["清理一下游戏目录所在盘的空间，至少留几个 GB",
        "把不玩的版本删掉也能腾出不少"], None, 11),

    # 16. 权限不足
    _r("permission", [
        r"access\s+is\s+denied", r"permission\s+denied", r"拒绝访问", r"没有权限",
        r"forbidden.{0,20}(write|create|delete)",
    ], "权限不够",
       "启动器没有权限读写游戏目录或某个文件——常见于游戏目录放在 C 盘 Program Files 等受保护位置，或文件被别的程序占用。",
       ["把游戏目录挪到普通位置（比如 D 盘或文档目录）",
        "关掉正在占用文件的程序（杀毒软件、网盘同步）再试",
        "必要时右键「以管理员身份运行」启动器"], None, 9),

    # 17. 文件 / 路径不存在（前面更具体的规则没命中时才归到这里）
    _r("path", [
        r"the\s+system\s+cannot\s+find\s+the\s+file", r"系统找不到指定的文件",
        r"no\s+such\s+file\s+or\s+directory", r"路径.{0,10}(不存在|无效)",
        r"filenotfounderror", r"file\s+not\s+found",
    ], "文件或路径不存在",
       "要用的文件（版本、Java、资源包等）不在它该在的位置：可能被删了、移动了，或者路径里有特殊字符没被正确处理。",
       ["在「版本管理」里确认版本还在，不在就重新下载",
        "检查「设置」页的 Java 路径和游戏目录是否有效",
        "游戏目录路径尽量别带中文或空格"], "fix_assets", 5),

    # 18. 服务器运行中崩溃
    _r("server_tick", [
        r"exception\s+in\s+server\s+tick\s+loop", r"server\s+thread.{0,20}crash",
        r"watchdog.{0,20}(timeout|timed\s+out)", r"server\s+crashed",
    ], "服务器运行中崩了",
       "服务器主循环里抛了异常导致崩溃，通常是某个区块/实体数据有问题，或某个插件/模组在服务端报错。",
       ["先备份整个服务器目录再动手",
        "看报错定位到的问题区块/实体，在游戏里删掉它",
        "反复崩就看看最近加的服务端模组/插件，先移除试试"], "open_log", 9),

    # 19. 兜底：有异常但没认出具体原因（负分，任何具体规则都能压过它）
    _r("generic", [
        r"\bexception\b", r"\berror\b", r"错误", r"失败", r"\bfatal\b", r"crash",
    ], "没认出具体原因",
       "报错信息超出了内置规则的覆盖范围，暂时只能定位到“确实出错了”。原始报错已经放在下面，可以复制去搜索或反馈。",
       ["复制下方原始报错，到搜索引擎或社区搜一下",
        "带上报错信息到项目群里反馈，很快会有人帮你看"], "copy", -20),
]


# ---------------------------------------------------------------- 结构化解析
_CRASH_HEADER = re.compile(r"^----\s*Minecraft Crash Report\s*----", re.I)
_STACK_LINE = re.compile(r"^\s+at\s+\S+")
_SUPPRESSED = re.compile(r"^\s*\.\.\.\s+\d+\s+more\s*$")
_JAVA_MAJOR = {"1.8": 8, "8": 8, "11": 11, "16": 16, "17": 17, "21": 21, "22": 22, "23": 23}
# JVM class file major → Java 大版本（52=Java 8, 61=Java 17, 65=Java 21）
_CLASS_MAJOR = {52: 8, 53: 9, 54: 10, 55: 11, 56: 12, 57: 13, 58: 14,
                59: 15, 60: 16, 61: 17, 62: 18, 63: 19, 64: 20, 65: 21,
                66: 22, 67: 23}


def _java_major_from_version(s):
    """从 'Java Version: 21.0.3' 或 '1.8.0_382' 里取大版本号。"""
    m = re.search(r"\b(1\.[89]|\d{1,2})(?:[.\-+_]|$)", str(s or ""))
    if not m:
        return 0
    return _JAVA_MAJOR.get(m.group(1), 0)


def needed_java(mc):
    """按 Minecraft 版本给出期望的 Java 大版本。"""
    m = re.match(r"^1\.(\d+)(?:\.(\d+))?", str(mc or "").strip())
    if m:
        minor, patch = int(m.group(1)), int(m.group(2) or 0)
        if minor >= 20 and patch >= 5:
            return 21
        if minor >= 17:
            return 17
        if minor == 17:
            return 16
        return 8
    m = re.match(r"^(\d+)\.(\d+)", str(mc or "").strip())
    if m:
        return 21 if int(m.group(1)) >= 20 else 17
    return 0


def parse_crash(text):
    """从崩溃报告 / 日志里抽出结构化字段，供打分、证据展示和一键修复用。"""
    lines = str(text or "").splitlines()
    info = {"description": "", "causes": [], "java": "", "mc": "", "mods": [],
            "evidence": [], "stack_lines": 0, "is_report": False}
    for i, ln in enumerate(lines[:40]):
        if _CRASH_HEADER.match(ln.strip()):
            info["is_report"] = True
        s = ln.strip()
        if s.startswith("Description:"):
            for nxt in lines[i + 1:i + 4]:
                if nxt.strip():
                    info["description"] = nxt.strip()[:300]
                    break
            break
    if not info["description"]:
        for ln in lines[:12]:
            s = ln.strip()
            if s and not s.startswith(("----", "Time:", "java.", "org.", "net.", "at ")):
                info["description"] = s[:300]
                break
    for ln in lines:
        s = ln.strip()
        if s.startswith("Caused by:"):
            info["causes"].append(s[:400])
        elif s.startswith("Java Version:"):
            info["java"] = s.split(":", 1)[1].strip()[:120]
        elif s.startswith("Minecraft Version:"):
            info["mc"] = s.split(":", 1)[1].strip()[:60]
        elif s.startswith("Loaded Mods:") or s.startswith("Mod List:"):
            info["mods"] = [x.strip() for x in s.split(":", 1)[1].split(",") if x.strip()][:60]

    # 关键证据：描述 + 最内层 Caused by + 首个有信息量的异常/失败行
    ev = []
    if info["description"]:
        ev.append(info["description"])
    if info["causes"]:
        ev.append(info["causes"][-1])
    for ln in lines:
        s = ln.strip()[:240]
        if not s or _STACK_LINE.match(ln) or _SUPPRESSED.match(s):
            continue
        if (not s.startswith(("Description:", "Stacktrace:", "-- ", "----"))
                and re.search(r"(exception|error|fatal|failed|caused by|missing|corrupt|invalid|找不到|缺失)",
                              s, re.I) and s not in ev):
            ev.append(s)
            if len(ev) >= 4:
                break
    info["evidence"] = ev[:4]
    info["stack_lines"] = sum(1 for ln in lines if _STACK_LINE.match(ln) or _SUPPRESSED.match(ln))
    return info


def _line_weight(ln, parsed):
    s = ln.strip()
    if not s:
        return 0
    if s == parsed["description"] or s.startswith("Caused by:"):
        return 10.0
    if _STACK_LINE.match(ln) or _SUPPRESSED.match(s):
        return 0.5
    if s.startswith(("----", "Description:", "Stacktrace:", "-- System Details", "Time:")):
        return 0.5
    return 3.0


def _score_rule(rule, lines, parsed, window, ctx):
    score = 0.0
    hit = ""
    for pat in rule["keys"]:
        best = (0.0, "")
        for ln in lines:
            if re.search(pat, ln, re.IGNORECASE):
                w = _line_weight(ln, parsed)
                if w > best[0]:
                    best = (w, ln.strip()[:240])
        if not best[1] and window != lines:
            for ln in window:
                if re.search(pat, ln, re.IGNORECASE):
                    w = _line_weight(ln, parsed)
                    if w > best[0]:
                        best = (w, ln.strip()[:240])
        if best[1]:
            score += min(best[0], 8.0)   # 单条正则封顶，避免同一规则刷分
            if best[0] > 0 or not hit:
                hit = best[1]
    if not hit:
        return 0.0, ""
    score += rule.get("weight", 0)
    # 上下文加成：确认当前 Java 与目标版本需求确实对不上
    if rule["id"] == "java_version" and ctx:
        cur = int(ctx.get("java_major") or 0) or _java_major_from_version(parsed["java"])
        need = _need_java_from_text("\n".join(lines), ctx, parsed)
        if cur and need and cur != need:
            score += 15
    return score, hit


def _need_java_from_text(text, ctx, parsed):
    """优先级：报错里的 class file major > 崩溃报告/上下文里的游戏版本推断。"""
    m = re.search(r"class\s+file\s+(?:major\s+)?version\s+(\d+)", text or "", re.I)
    if m:
        v = _CLASS_MAJOR.get(int(m.group(1)), 0)
        if v:
            return v
    return needed_java((ctx or {}).get("mc") or parsed["mc"])


def _extract_detail(rule_id, hit, text, parsed, ctx):
    """从命中行里提取具体线索（缺哪个 Mod、哪份资源、当前/需要哪个 Java），生成动作参数。"""
    summary = ""
    actions = list(next((r["actions"] for r in RULES if r["id"] == rule_id), []))
    data = {}
    if rule_id == "missing_dep":
        # 只认 ASCII mod id，避免中文描述被抓进去；优先在 Caused by 链里找带引号的前置名
        src = "\n".join(parsed["causes"]) or hit or text or ""
        m = (re.search(r"(?:requires?|depends?\s+on)\s+['\"]([A-Za-z0-9_.\-]+)['\"]", src, re.I)
             or re.search(r"missing\s+mods?\s+['\"]?([A-Za-z0-9_.\-]+)['\"]?", src, re.I)
             or re.search(r"(?:requires?|depends?\s+on)\s+(?:mod\s+)?([A-Za-z][A-Za-z0-9_.\-]{2,})",
                          src, re.I))
        if m and m.group(1).lower() != "mod":
            data["mod"] = m.group(1)
            summary = f"缺少前置 Mod：{m.group(1)}"
        else:
            summary = "缺前置 Mod"
    elif rule_id in ("assets", "libraries"):
        m = re.search(r"((?:assets|libraries)[/\\\w.\-]+)", text or "", re.I)
        if m:
            data["path"] = m.group(1)[:180]
            summary = f"文件缺失或损坏：{m.group(1)[:100]}"
        else:
            summary = "游戏资源或运行库没下全"
    elif rule_id == "java_version":
        cur = int((ctx or {}).get("java_major") or 0) or _java_major_from_version(parsed["java"])
        need = _need_java_from_text(text, ctx, parsed)
        data = {"current": cur, "need": need}
        if cur and need and cur != need:
            summary = f"Java 版本不对（当前 {cur}，需要 {need}）"
        elif need:
            summary = f"Java 版本不对（需要 {need}）"
        else:
            summary = "Java 版本不匹配"
    elif rule_id == "oom":
        ram = (ctx or {}).get("ram") or ""
        summary = f"内存不够用{('（当前分配 ' + str(ram) + ' GB）') if ram else ''}"
    return {"summary": summary, "actions": [{"id": a, "data": data} for a in actions]}


def analyze(text, ctx=None):
    """分析一段错误文本。命中返回 dict，未命中返回 None。"""
    if not text or not str(text).strip():
        return None
    text = str(text)
    lines = text.splitlines()
    window = text[-8000:].splitlines() if len(text) > 8000 else lines
    parsed = parse_crash(text)
    best_rule, best_score, best_hit = None, 0.0, ""
    for rule in RULES:
        score, hit = _score_rule(rule, lines, parsed, window, ctx or {})
        if score > best_score:
            best_rule, best_score, best_hit = rule, score, hit
    if best_rule is None:
        return None
    detail = _extract_detail(best_rule["id"], best_hit, text, parsed, ctx or {})
    ev = [e for e in parsed["evidence"] if e != best_hit]
    evidence = ([best_hit] if best_hit else []) + ev
    return {
        "rule_id": best_rule["id"],
        "title": best_rule["title"],
        "reason": best_rule["reason"],
        "tips": best_rule["tips"],
        "hit": best_hit,
        "evidence": evidence[:4],
        "summary": detail["summary"],
        "actions": detail["actions"],
        "score": round(best_score, 1),
        "parsed": parsed,
    }


def key_line(text):
    """从一段日志里挑出最像"罪魁祸首"的几行（优先 Description / Caused by）。"""
    parsed = parse_crash(text)
    if parsed["evidence"]:
        return "\n".join(parsed["evidence"][:4])
    lines = [ln.strip()[:240] for ln in str(text).splitlines() if ln.strip()]
    marked = [ln for ln in lines
              if re.search(r"exception|error|错误|失败|fatal|caused by", ln, re.IGNORECASE)]
    if not marked:
        return "\n".join(lines[-3:])
    return "\n".join(marked[-4:])
