#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天涯体自检器 / tianya voice checker
用法：
    python3 check_voice.py draft.txt
    python3 check_voice.py draft.txt --json
    cat draft.txt | python3 check_voice.py -

只依赖标准库。阈值来自 references/语体指纹.md（270 篇天涯长帖 + 3447 条标题的统计）。
"""
import sys, re, json, argparse, statistics

# ---------- 词表 ----------

# 强 AI 腔：出现一个就露馅
AI_STRONG = [
    "综上所述", "总而言之", "总的来说", "值得注意", "值得一提", "不可否认", "毋庸置疑",
    "显而易见", "由此可见", "从某种意义上", "某种程度上", "在一定程度上", "换言之",
    "希望以上", "希望这些", "希望对你有", "如果还有其他", "欢迎随时", "作为一个AI",
    "作为一个 AI", "需要我们", "让我们", "赋能", "抓手", "闭环", "颗粒度", "底层逻辑",
    "至关重要", "不可或缺", "彰显", "诠释", "诉说着", "无声地", "令人深思", "发人深省",
    "细思极恐", "时代的洪流", "命运的齿轮", "岁月的长河", "仿佛在", "宛如",
]
# 弱 AI 腔：本身不算错，但密度高就是 AI
AI_WEAK = ["此外", "因此", "然而", "首先", "其次", "再次", "最后", "不仅", "而且", "更是",
           "进一步", "同时", "另外", "总之", "综上", "一方面", "另一方面", "与此同时"]

# 口语标记（真实语料约 3.2/千字）
COLLOQUIAL = ["呵呵", "哈哈", "嘿嘿", "唉", "哎", "咋", "啥", "咱", "俺", "反正", "其实",
              "说白了", "你说", "你看", "得了", "算了", "行吧", "那啥", "啥的", "呗",
              "吧", "呢", "啊", "嘛", "哦", "哟", "嘞", "折腾", "搞定", "整得", "弄明白"]

# 天涯标记
TIANYA = ["楼主", "本楼主", "LZ", "兄弟", "大哥", "哥们", "涯友", "筒子", "童鞋", "看官",
          "沙发", "板凳", "地板", "前排", "马克", "MARK", "记号", "留名", "路过", "围观",
          "顶一个", "顶起", "帮顶", "神贴", "神帖", "太监", "待续", "还更不更", "更了",
          "各位", "姑娘"]

# 脏话（按天涯频次排序，用于密度）
SWEARS = ["TMD", "他妈", "尼玛", "傻逼", "SB", "我靠", "滚蛋", "放屁", "扯淡", "卧槽", "我擦", "靠"]

# 结尾升华词
ENDING_WORDS = ["希望", "愿", "未来", "时代", "相信", "终将", "或许", "值得", "让我们",
                "意义", "价值", "思考", "共勉", "启发", "人生", "感谢", "支持"]

# 首句客套 / 客服腔
OPEN_CLICHES = ["好的", "当然可以", "明白了", "这是一个", "这个问题", "让我们", "首先",
                "你提到的", "根据你", "了解", "没问题"]
CLOSING_CLICHES = ["希望对你", "希望对你有", "还有其他", "随时", "有帮助", "帮到你", "欢迎", "祝你"]


def chinese_len(s: str) -> int:
    return len(re.sub(r"\s", "", s))


def analyze(text: str):
    raw = text.strip()
    # 去掉 markdown 结构行带来的干扰，但单独记录
    md_flags = {
        "标题": bool(re.search(r"^#{1,6}\s", raw, re.M)),
        "加粗": bool(re.search(r"\*\*[^*]+\*\*", raw)),
        "列表": bool(re.search(r"^\s*[-*+]\s|^\s*\d+[.)]\s", raw, re.M)),
        "代码块": "```" in raw,
        "emoji": bool(re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", raw)),
    }
    # 正文（去 markdown 符号，保留文字）
    body = re.sub(r"```.*?```", "", raw, flags=re.S)
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)
    body = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", body)
    body = re.sub(r"<[^>]+>", "", body)
    body = re.sub(r"[#*`>_|]", "", body)
    body = body.strip(" \n-—")

    n = chinese_len(body)
    if n == 0:
        return {"error": "空文本"}

    # 句 / 段
    sents = []
    for para in re.split(r"\n\s*\n", body):
        for s in re.split(r"[。！？!?…]+", re.sub(r"\s+", "", para)):
            if len(s) >= 2:
                sents.append(len(s))
    paras = [len(re.sub(r"\s", "", p)) for p in re.split(r"\n\s*\n", body) if p.strip()]
    if not sents:
        sents = [n]

    mean_s = statistics.mean(sents)
    cv_s = (statistics.pstdev(sents) / mean_s) if mean_s else 0
    cv_p = (statistics.pstdev(paras) / statistics.mean(paras)) if len(paras) > 1 and statistics.mean(paras) else 0

    denom = max(n, 300)

    def per_k(ch, s=None):
        s = body if s is None else s
        return round(s.count(ch) / denom * 1000, 2)

    punct = {c: per_k(c) for c in "，。！？、；：“”‘’——…"}
    punct["……"] = round(body.count("……") / n * 1000, 2)

    def count_list(lst):
        return {w: body.count(w) for w in lst if body.count(w)}

    ai_strong = count_list(AI_STRONG)
    ai_weak = count_list(AI_WEAK)
    colloq = count_list(COLLOQUIAL)
    tianya = count_list(TIANYA)
    swears = count_list(SWEARS)

    # 密度（每千字）
    d_ai_strong = sum(ai_strong.values()) / denom * 1000
    d_ai_weak = sum(ai_weak.values()) / denom * 1000
    d_colloq = sum(colloq.values()) / denom * 1000
    d_tianya = sum(tianya.values()) / denom * 1000
    # 脏话单独：避免"靠""他妈"在说话里误伤，按列表里最脏的几个算
    d_swear = sum(swears.values()) / denom * 1000

    # 具体信息：数字/年份/书名号/引号短语
    nums = re.findall(r"\d+(?:\.\d+)?", body)
    years = re.findall(r"(?:19|20)\d{2}\s*年", body)
    cn_nums = re.findall(r"[一二三四五六七八九十百千万零两]{2,}(?:多|来|余)?(?:块|元|万|千|百|平|米|岁|年|个|人|天|月|号|点|倍|成|层|斤|里|分钟|小时)", body)
    quotes = re.findall(r"[“\"][^”\"]{2,20}[”\"]", body)
    concrete = len(nums) + len(years) + len(cn_nums) + len(quotes)
    d_concrete = concrete / denom * 1000

    # 第一人称 / 称呼 / 自纠 / 跑题
    first_person = body.count("我")
    has_correction = bool(re.search(r"说远了|回正题|扯回来|不对[，,]?是|记错了|写错了|说岔了", body))

    # 结尾
    tail = body[-45:]
    ending_flag = [w for w in ENDING_WORDS if w in tail]
    first_line = body.split("\n", 1)[0][:40]
    open_cliche = [w for w in OPEN_CLICHES if w in first_line]
    closing_cliche = [w for w in CLOSING_CLICHES if w in tail]

    # 三段式检测
    tri = sum(1 for w in ("首先", "其次", "最后") if w in body)

    metrics = {
        "chars": n,
        "sent_count": len(sents),
        "sent_mean": round(mean_s, 1),
        "sent_median": statistics.median(sents),
        "sent_cv": round(cv_s, 2),
        "sent_min": min(sents),
        "sent_max": max(sents),
        "para_count": len(paras),
        "para_mean": round(statistics.mean(paras), 1) if paras else 0,
        "para_cv": round(cv_p, 2),
        "punct_per_k": punct,
        "ai_strong": ai_strong,
        "ai_weak": ai_weak,
        "colloquial": colloq,
        "tianya": tianya,
        "swears": swears,
        "d_ai_strong": round(d_ai_strong, 2),
        "d_ai_weak": round(d_ai_weak, 2),
        "d_colloq": round(d_colloq, 2),
        "d_tianya": round(d_tianya, 2),
        "d_swear": round(d_swear, 2),
        "d_concrete": round(d_concrete, 2),
        "concrete_hits": {"numbers": len(nums), "years": len(years), "cn_numbers": len(cn_nums), "quotes": len(quotes)},
        "first_person": first_person,
        "has_correction": has_correction,
        "ending_words": ending_flag,
        "open_cliche": open_cliche,
        "closing_cliche": closing_cliche,
        "tri": tri,
        "markdown": md_flags,
    }

    # ---------- 打分 ----------
    score = 70
    notes = []

    # AI 词
    if ai_strong:
        d = min(30, 10 * len(ai_strong))
        score -= d
        notes.append(("扣 %d" % d, "AI 强词命中：%s（真实语料里几乎为零）" % "、".join(ai_strong.keys())))
    if d_ai_weak > 8:
        score -= 12
        notes.append(("扣 12", "连接词太密（%.1f/千字，真实长帖约 2–4）：%s" % (d_ai_weak, "、".join(list(ai_weak)[:6]))))
    elif d_ai_weak > 5:
        score -= 5
        notes.append(("扣 5", "连接词偏密（%.1f/千字）：%s" % (d_ai_weak, "、".join(list(ai_weak)[:6]))))

    # 结构病
    if any(md_flags.values()):
        bad = [k for k, v in md_flags.items() if v]
        score -= 12
        notes.append(("扣 12", "有 markdown/emoji 结构（%s），天涯聊天和回帖是纯文本" % "、".join(bad)))
    if tri >= 2:
        score -= 8
        notes.append(("扣 8", "“首先/其次/最后”三段式，改成“头一个/再一个/说回来”"))

    # 句长
    if n < 120:
        pass
    elif cv_s < 0.28:
        score -= 18
        notes.append(("扣 18", "句长太齐（CV %.2f，真实 0.83，门槛 0.6）：AI 的典型指纹" % cv_s))
    elif cv_s < 0.45:
        score -= 8
        notes.append(("扣 8", "句长偏齐（CV %.2f）：插两个 3–6 字短句，再放一句 35 字以上的" % cv_s))
    elif cv_s >= 0.6:
        score += 6
        notes.append(("加 6", "句长有起伏（CV %.2f）" % cv_s))

    if len(paras) >= 4 and cv_p < 0.18:
        score -= 4
        notes.append(("扣 4", "段落长度太均匀（CV %.2f）" % cv_p))

    # 标点
    if punct["！"] > 8:
        score -= 6
        notes.append(("扣 6", "感叹号太密（%.1f/千字，真实 1.2）" % punct["！"]))
    if punct["、"] > 6:
        score -= 6
        notes.append(("扣 6", "顿号成串（%.1f/千字，真实 2.1），像排比句" % punct["、"]))
    if punct["……"] + punct["…"] > 10:
        score -= 4
        notes.append(("扣 4", "省略号太多（%.1f/千字）" % (punct["……"] + punct["…"])))

    # 脏话
    if d_swear > 10:
        score -= 10
        notes.append(("扣 10", "脏话过量（%.1f/千字）：每 300 字最多一个" % d_swear))

    # 结尾
    if ending_flag:
        score -= 10
        notes.append(("扣 10", "结尾有升华/感谢词：%s——删掉，换一句硬话或半截话" % "、".join(ending_flag)))
    if closing_cliche:
        score -= 10
        notes.append(("扣 10", "客服式收尾：%s" % "、".join(closing_cliche)))
    if open_cliche:
        score -= 8
        notes.append(("扣 8", "首句客套：%s——第一句该接话或下判断" % "、".join(open_cliche)))

    # 具体与口语
    if concrete == 0:
        score -= 10
        notes.append(("扣 10", "全文零数字零引号，没有具体信息"))
    elif d_concrete >= 1.0:
        score += 8
        notes.append(("加 8", "具体信息够（%.1f 处/千字）" % d_concrete))
    elif d_concrete < 0.5:
        score -= 4
        notes.append(("扣 4", "具体信息偏少（%.1f 处/千字）：补个年份、地名、钱数" % d_concrete))

    if 1.5 <= d_colloq <= 8:
        score += 10
        notes.append(("加 10", "口语密度合适（%.1f/千字）" % d_colloq))
    elif 0.5 <= d_colloq < 1.5:
        score += 4
        notes.append(("加 4", "口语偏少（%.1f/千字，真实约 3）" % d_colloq))
    elif d_colloq < 0.5:
        score -= 8
        notes.append(("扣 8", "几乎没有口语标记（%.1f/千字）：像文件，不像人说话" % d_colloq))
    elif d_colloq > 16:
        score -= 6
        notes.append(("扣 6", "语气词过密（%.1f/千字），像在演" % d_colloq))

    if tianya:
        score += 4
        notes.append(("加 4", "有天涯标记：%s" % "、".join(tianya.keys())))
    if first_person >= 1:
        score += 2
    if has_correction:
        score += 4
        notes.append(("加 4", "有自我更正/跑题拉回，人味加分"))

    score = max(0, min(100, score))

    if score >= 85:
        grade = "像"
    elif score >= 75:
        grade = "基本像"
    elif score >= 60:
        grade = "能用，还差口气"
    elif score >= 45:
        grade = "AI 味重"
    else:
        grade = "完全不像"

    return {"score": score, "grade": grade, "metrics": metrics, "notes": notes}


def render(res):
    if "error" in res:
        return "错误：" + res["error"]
    m = res["metrics"]
    lines = []
    lines.append("=" * 56)
    lines.append("天涯体自检  得分 %d/100  【%s】" % (res["score"], res["grade"]))
    lines.append("=" * 56)
    lines.append("字数 %d ｜ 句 %d 句，句长均值 %.1f / 中位 %s / 最短 %d / 最长 %d ｜ 句长CV %.2f（真实 0.83）"
                 % (m["chars"], m["sent_count"], m["sent_mean"], m["sent_median"], m["sent_min"], m["sent_max"], m["sent_cv"]))
    lines.append("段 %d 段，段均 %.1f 字，段长CV %.2f ｜ 具体信息 %.1f 处/千字 ｜ 口语 %.1f/千字 ｜ 天涯标记 %.1f/千字 ｜ 脏话 %.1f/千字"
                 % (m["para_count"], m["para_mean"], m["para_cv"], m["d_concrete"], m["d_colloq"], m["d_tianya"], m["d_swear"]))
    lines.append("标点/千字：！%.1f  ？%.1f  、%.1f  ……%.1f  逗号%.1f（真实：1.2 / 2.0 / 2.1 / 1.3 / 41.8）"
                 % (m["punct_per_k"]["！"], m["punct_per_k"]["？"], m["punct_per_k"]["、"], m["punct_per_k"]["……"], m["punct_per_k"]["，"]))
    if m["ai_strong"] or m["ai_weak"] or m["colloquial"] or m["tianya"]:
        if m["ai_strong"]:
            lines.append("AI 强词：" + "、".join("%s×%d" % (k, v) for k, v in m["ai_strong"].items()))
        if m["ai_weak"]:
            lines.append("AI 弱词：" + "、".join("%s×%d" % (k, v) for k, v in m["ai_weak"].items()))
        if m["colloquial"]:
            lines.append("口语词：" + "、".join("%s×%d" % (k, v) for k, v in list(m["colloquial"].items())[:12]))
        if m["tianya"]:
            lines.append("天涯标记：" + "、".join("%s×%d" % (k, v) for k, v in m["tianya"].items()))
    lines.append("-" * 56)
    for delta, note in res["notes"]:
        lines.append("  [%s] %s" % (delta, note))
    lines.append("-" * 56)
    if res["score"] < 75:
        lines.append("改的方向：先删结尾升华和 AI 词，再插短句，再补一处具体（年份/地名/数字/亲戚），最后检查第一句是否接话。")
    lines.append("参照：references/语体指纹.md、references/反模式与改写.md")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="天涯体自检")
    ap.add_argument("path", help="文本文件路径，或用 - 读 stdin")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()
    if args.path == "-":
        text = sys.stdin.read()
    else:
        with open(args.path, "r", encoding="utf-8") as f:
            text = f.read()
    res = analyze(text)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render(res))


if __name__ == "__main__":
    main()
