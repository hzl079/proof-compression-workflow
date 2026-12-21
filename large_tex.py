"""Structural indexing for single-file LaTeX proof replacements."""

from bisect import bisect_left
from collections import defaultdict
import re

HEADING = re.compile(r"^\s*\\(part|section|subsection|subsubsection)\*?\{(.+)")
TOKEN = re.compile(r"\\(begin|end)\{([^{}]+)\}|\\([\[\]])|\\[\\{}]|([{}])")
LINK = re.compile(r"\\(label|eqref|ref|autoref|cref|Cref|pageref)\*?\{([^{}]+)\}")
OPAQUE = {"verbatim", "verbatim*", "lstlisting", "minted"}
STATEMENT = re.compile(r"^\s*\\begin\{(theorem|lemma|proposition|corollary|claim)\*?\}")
ERH_FINGERPRINT = "7231eac3da04b6f8"


def uncomment(line):
    comment = re.search(r"(?<!\\)((?:\\\\)*)%", line)
    return line[:comment.end()-1] if comment else line


def structural_cuts(lines):
    stack = []
    states = [tuple(stack)]
    for i, line in enumerate(lines):
        if stack and stack[-1][0] in OPAQUE:
            if re.match(r"^\s*\\end\{" + re.escape(stack[-1][0]) + r"\}", line):
                stack.pop()
        else:
            for token in TOKEN.finditer(line):
                mode, name, bracket, brace = token.groups()
                if mode is None and bracket is None and brace is None:
                    continue
                name = name or ("display" if bracket else "group")
                if mode == "begin" or bracket == "[" or brace == "{":
                    stack.append((name, i))
                    if name in OPAQUE:
                        break
                elif stack and stack[-1][0] == name:
                    stack.pop()
                else:
                    raise ValueError(f"第 {i+1} 行的环境结束符没有匹配的起点（{name}）")
        states.append(tuple(stack))
    return states


def label_index(lines):
    definitions = defaultdict(list)
    references = defaultdict(list)
    for i, line in enumerate(lines, 1):
        for match in LINK.finditer(line):
            command, keys = match.groups()
            for key in keys.split(","):
                target = definitions if command == "label" else references
                target[key.strip()].append(i)
    return definitions, references


class Paper:
    def __init__(self, lines, fingerprint, include_front=False):
        self.lines = lines
        self.clean = [uncomment(line) for line in lines]
        self.states = structural_cuts(self.clean)
        if self.states[-1]:
            raise ValueError("原稿含未闭合环境")
        self.headings = {}
        self.boundaries = {0, len(lines)}
        for i, line in enumerate(self.clean):
            match = HEADING.match(line)
            if match and tuple(name for name, _ in self.states[i]) in ((), ("document",)):
                self.headings[i] = (match[1], match[2].split(r"\label{", 1)[0].removesuffix("}").strip())
            if match or re.match(r"^\s*\\(?:begin|end)\{", line):
                self.boundaries.update((i, i + 1))
            if not line.strip():
                self.boundaries.update((i, i + 1))
        self.labels, self.refs = label_index(self.clean)
        self.start = next((i+1 for i, line in enumerate(self.clean) if line.strip() == r"\begin{document}"), 0)
        if fingerprint.startswith(ERH_FINGERPRINT) and not include_front:
            self.start = 1532
        stops = (r"\appendix", r"\begin{thebibliography}", r"\end{document}")
        self.stop = next((i for i in range(self.start, len(lines))
                          if self.clean[i].lstrip().startswith(stops)), len(lines))
        self.sections = [i for i, (level, _) in self.headings.items()
                         if self.start <= i < self.stop and level == "section"]
        self.proofs = self.proof_blocks()

    def proof_blocks(self):
        closed = {}
        for i in range(self.start, self.stop):
            current = self.states[i+1]
            for block in self.states[i]:
                if block not in current:
                    closed[block] = i+1
        blocks = []
        previous_statement = None
        for (kind, begin), end in sorted(closed.items(), key=lambda pair: pair[0][1]):
            statement = STATEMENT.match(self.clean[begin])
            if statement and kind.rstrip("*") == statement[1]:
                previous_statement = (begin, end)
            if kind != "proof" or not self.clean[begin].lstrip().startswith(r"\begin{proof}"):
                continue
            first = begin
            if previous_statement and previous_statement[1] <= begin:
                start, stop = previous_statement
                if not any(line.strip() for line in self.clean[stop:begin]):
                    first = start
            labels = [label for label, nums in self.labels.items()
                      if any(first+1 <= n <= end for n in nums)]
            blocks.append((first+1, end, labels))
        return blocks

    def proof_index(self, first, last):
        return [{"原稿": [start, end], "标记": labels,
                 "区间外引用位置": self.external_calls(start, end)}
                for start, end, labels in self.proofs if first <= start and end <= last]

    def omitted_content_lines(self, steps):
        covered = {i for step in steps for i in range(step["start"], step["end"]+1)}
        return sum(bool(self.clean[i-1].strip()) for i in covered)

    def preview(self, first, last):
        return "\n".join(f"{i}  {self.lines[i-1]}" for i in range(first, last+1))

    def external_calls(self, first, last):
        return {key: [i for i in self.refs.get(key, []) if i < first or i > last]
                for key, positions in self.labels.items()
                if any(first <= i <= last for i in positions)
                and any(i < first or i > last for i in self.refs.get(key, []))}

    def check_patch(self, item, window, minimum=None):
        first, last, replacement = item["start"], item["end"], item["replacement"]
        problems = []
        if not window["start"] <= first <= last <= window["end"]:
            return {}, ["替换区间超出扫描窗口"]
        begin, stop = first-1, last
        if begin not in self.boundaries or stop not in self.boundaries:
            problems.append("替换边界应落在段落、标题或 LaTeX 环境边界")
        if self.states[begin] != self.states[stop]:
            problems.append("起止位置不在同一外层环境内")
        cleaned = [uncomment(line) for line in replacement.splitlines()]
        try:
            if structural_cuts(cleaned)[-1]:
                problems.append("替换稿存在未闭合的 LaTeX 环境")
        except ValueError as exc:
            problems.append("替换稿中" + str(exc))
        old = self.clean[begin:stop]
        old_content = "".join("".join(line.split()) for line in old)
        new_content = "".join("".join(line.split()) for line in cleaned)
        old_chars, new_chars = len(old_content), len(new_content)
        change = (new_chars - old_chars) / max(old_chars, 1)
        metrics = {"原稿物理行": stop-begin, "替换稿物理行": len(cleaned),
                   "原稿非空白字符": old_chars, "替换稿非空白字符": new_chars,
                   "字符变化比例": change, "外部引用": self.external_calls(first, last)}
        if minimum is not None and stop-begin < minimum:
            problems.append(f"原稿替换区间不足 {minimum} 行")
        if not new_chars:
            problems.append("替换稿缺少数学内容")
        elif old_content == new_content:
            problems.append("替换稿只有空白、换行或注释变化")
        if any(line.lstrip().startswith(r"\appendix") for line in cleaned):
            problems.append("替换稿包含附录起始命令")
        labels, refs = label_index(cleaned)
        missing = metrics["外部引用"].keys() - labels.keys()
        if missing:
            problems.append("丢失区间外仍引用的标签 " + "、".join(sorted(missing)))
        existing_elsewhere = {key for key, nums in self.labels.items()
                              if any(i < first or i > last for i in nums)}
        duplicates = {key for key, nums in labels.items()
                      if len(nums) > 1 or key in existing_elsewhere}
        if duplicates:
            problems.append("重复定义标签 " + "、".join(sorted(duplicates)))
        dangling = refs.keys() - labels.keys() - existing_elsewhere
        if dangling:
            problems.append("替换稿引用了未定义的标签 " + "、".join(sorted(dangling)))
        return metrics, problems

    def plan(self, minimum, maximum):
        if self.stop - self.start < minimum:
            return []
        section_cuts = sorted({self.start, *self.sections, self.stop})
        outer_anchors = sorted(i for i in self.boundaries
                               if self.start <= i <= self.stop
                               and tuple(name for name, _ in self.states[i]) in ((), ("document",)))
        structural = sorted({*section_cuts, *(i for i in self.headings if self.start <= i <= self.stop)})
        windows = {}

        def add(first, last, approach):
            if minimum <= last-first <= maximum and self.states[first] == self.states[last]:
                windows.setdefault((first, last), approach)

        # Cover individual sections, overlapping deep sections at a subsection or paragraph.
        for start, stop in zip(section_cuts, section_cuts[1:]):
            left = start
            overlap = minimum // 2
            while stop-left > maximum:
                candidates = [i for i in structural if left+maximum*2//3 <= i <= left+maximum]
                if not candidates:
                    candidates = [i for i in outer_anchors if left+maximum//2 <= i <= left+maximum]
                if not candidates:
                    break
                right = candidates[-1]
                add(left, right, "章内")
                step = max(left+1, right-overlap)
                left = outer_anchors[bisect_left(outer_anchors, step)]
            add(left, stop, "章内")

        # Let each section junction be explored in one session, even across part boundaries.
        for start, middle, stop in zip(section_cuts, section_cuts[1:], section_cuts[2:]):
            eligible = [i for i in structural if max(start, middle-maximum//2) <= i < middle]
            left = eligible[0] if eligible else middle
            if middle-left < minimum//2:
                eligible = [i for i in outer_anchors if max(start, middle-maximum//2) <= i < middle]
                left = eligible[0] if eligible else middle
            right_limit = min(stop, middle+maximum//2)
            eligible = [i for i in structural if middle < i <= right_limit]
            right = eligible[-1] if eligible else middle
            if right-middle < minimum//2:
                eligible = [i for i in outer_anchors if middle < i <= right_limit]
                right = eligible[-1] if eligible else middle
            if left < middle < right:
                add(left, right, "跨章")
        if not windows:
            add(self.start, self.stop, "正文")
        return [{"id": f"{first+1}-{last}", "start": first+1, "end": last, "kind": kind,
                 "headings": [title for i, (_, title) in self.headings.items() if first <= i < last
                              and self.headings[i][0] in ("section", "subsection")]}
                for (first, last), kind in sorted(windows.items())]
