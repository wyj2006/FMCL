import os
import re
import shlex
import traceback
from contextlib import redirect_stderr, redirect_stdout
from html import escape

import qtawesome as qta
from programs import exports
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QTextCursor, QTextOption
from PyQt6.QtWidgets import QApplication, QTextEdit
from result import is_ok
from termcolor import colored

import fmcllib.filesystem as fs
from fmcllib.filesystem import fileinfo
from fmcllib.function import Function
from fmcllib.setting import Setting

os.environ["FORCE_COLOR"] = "1"


class Terminal(QTextEdit):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(self.tr("终端"))
        self.resize(1000, 618)
        self.setWindowIcon(qta.icon("msc.terminal"))
        self.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)

        self.ansi_pattern = re.compile(r"\033\[([0-9;]*)m")
        self.ansi_background = "#ffffff"
        self.ansi_foreground = "#000000"
        self.ansi_bold = False
        self.ansi_italic = False
        self.ansi_underline = False
        self.ansi_reverse = False
        self.ansi_strike = False

        self.history: list[str] = []
        self.history_index = 0

        self.showPrompt()

    def keyPressEvent(self, e):
        if min(
            self.textCursor().anchor(), self.textCursor().position()
        ) - 1 < self.input_start and e.key() in (Qt.Key.Key_Backspace,):
            return

        if (
            e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
            and min(self.textCursor().anchor(), self.textCursor().position())
            >= self.input_start
            and self.history
        ):
            cursor = self.textCursor()
            cursor.setPosition(self.input_start)
            cursor.movePosition(
                QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
            self.setTextCursor(cursor)

            if e.key() == Qt.Key.Key_Up:
                self.history_index = max(self.history_index - 1, 0)
            elif e.key() == Qt.Key.Key_Down:
                self.history_index = min(self.history_index + 1, len(self.history))

            if 0 <= self.history_index < len(self.history):
                self.insertText(self.history[self.history_index])
            return

        if min(
            self.textCursor().anchor(), self.textCursor().position()
        ) < self.input_start and (
            e.key()
            in (Qt.Key.Key_Tab, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Delete)
            or e.matches(QKeySequence.StandardKey.Paste)
            or e.matches(QKeySequence.StandardKey.Cut)
            or (e.text() and e.text().isprintable())
        ):
            return

        if (
            e.matches(QKeySequence.StandardKey.Copy)
            and not self.textCursor().hasSelection()
        ):
            self.insertText("\n")
            self.showPrompt()

        if e.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.moveCursor(QTextCursor.MoveOperation.End)
            comand = self.toPlainText()[self.input_start :]
            super().keyPressEvent(e)
            self.runCommand(comand)
        else:
            super().keyPressEvent(e)

    def inputMethodEvent(self, e):
        if (
            min(self.textCursor().anchor(), self.textCursor().position())
            < self.input_start
        ):
            return
        return super().inputMethodEvent(e)

    def showPrompt(self):
        self.history_index = len(self.history)

        self.moveCursor(QTextCursor.MoveOperation.End)

        self.insertText(colored(fs.current_dir, "green"))
        if Setting().get("terminal.show_prompt_native_paths").unwrap_or(
            False
        ) and is_ok(r := fileinfo(fs.current_dir)):
            self.insertText(f"({', '.join(r.ok_value['native_paths'])})")
        self.insertText("$ ")

        self.input_start = self.textCursor().position()

    def insertFromMimeData(self, source):
        if (
            min(self.textCursor().anchor(), self.textCursor().position())
            < self.input_start
        ):
            return
        self.insertText(source.text())

    def runCommand(self, command: str):
        if not command.isspace():
            self.history.append(command)
        self.setReadOnly(True)

        args = shlex.split(command)
        match args[0] if args else None:
            case None:
                pass
            case "clear":
                self.clear()
            case "exit":
                QApplication.instance().quit()
            case a if a in exports:
                try:
                    with redirect_stdout(self), redirect_stderr(self):
                        exports[a](args[1:])
                except SystemExit:
                    pass
                except:
                    print(traceback.format_exc(), file=self)
            case a:
                name, _sep, index = a.partition("#")
                if os.path.exists(name):
                    self.runFunction([name], index, name, args[1:])
                elif is_ok(r := fileinfo(os.path.join(fs.current_dir, name))):
                    self.runFunction(r.ok_value["native_paths"], index, name, args[1:])
                else:
                    print(self.tr("'{program}'不存在").format(program=a), file=self)

        self.setReadOnly(False)
        self.showPrompt()

    def runFunction(self, native_paths: list[str], index: str, name: str, args):
        if len(native_paths) > 1 and not index:
            print(
                self.tr(
                    "'{function_name}'有'{native_paths_len}'个同名功能, 请使用'{function_name}#N'指定:"
                ).format(function_name=name, native_paths_len=len(native_paths)),
                file=self,
            )
            for i, native_path in enumerate(native_paths):
                print(
                    "    "
                    + self.tr("{function_name}#{i} {native_path}").format(
                        function_name=name, i=i, native_path=native_path
                    ),
                    file=self,
                )
        else:
            try:
                index = int(index) if index else 0
            except ValueError, TypeError:
                print(
                    self.tr("无效编号: {index}").format(index=index),
                    file=self,
                )
            else:
                if 0 <= index < len(native_paths):
                    try:
                        Function(native_paths[index]).run(*args)
                    except:
                        print(traceback.format_exc(), file=self)
                else:
                    print(self.tr("编号超出范围"), file=self)

    def write(self, text):
        self.insertText(text)
        return len(text)

    def clearLine(self):
        doc = self.document()
        cur = self.textCursor()
        end = cur.position()
        start = end
        while start > 0 and doc.characterAt(start - 1) not in (
            "\n",
            "\u2028",
            "\u2029",
        ):
            start -= 1
        if start == end:
            return

        cur.setPosition(start)
        cur.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cur.removeSelectedText()
        cur.setPosition(start)
        self.setTextCursor(cur)

    def insertText(self, text: str):
        for i, text in enumerate(text.replace("\r\n", "\n").split("\r")):
            if i:
                self.clearLine()

            html = ""
            last = 0
            for match in self.ansi_pattern.finditer(text):
                html += self.wrapStyle(text[last : match.start()])

                codes = match.group(1).split(";")
                i = 0
                while i < len(codes):
                    match codes[i:]:
                        case ["38", "5", a, *_] if a in ANSI_256_CODE:
                            self.ansi_foreground = ANSI_256_CODE[a]
                            i += 3
                        case ["48", "5", a, *_] if a in ANSI_256_CODE:
                            self.ansi_background = ANSI_256_CODE[a]
                            i += 3
                        case ["38", "2", r, g, b, *_]:
                            r, g, b = int(r), int(g), int(b)
                            self.ansi_foreground = f"#{r:02x}{g:02x}{b:02x}"
                            i += 5
                        case ["48", "2", r, g, b, *_]:
                            r, g, b = int(r), int(g), int(b)
                            self.ansi_background = f"#{r:02x}{g:02x}{b:02x}"
                            i += 5
                        case ["0", *_]:
                            self.ansi_background = "#ffffff"
                            self.ansi_foreground = "#000000"
                            self.ansi_bold = False
                            self.ansi_italic = False
                            self.ansi_underline = False
                            self.ansi_reverse = False
                            self.ansi_strike = False
                            i += 1
                        case ["1", *_]:
                            self.ansi_bold = True
                            i += 1
                        case ["3", *_]:
                            self.ansi_italic = True
                            i += 1
                        case ["4", *_]:
                            self.ansi_underline = True
                            i += 1
                        case ["7", *_]:
                            self.ansi_reverse = True
                            i += 1
                        case ["9", *_]:
                            self.ansi_strike = True
                            i += 1
                        case [a, *_] if a in ANSI_FORE_CODE:
                            self.ansi_foreground = ANSI_FORE_CODE[a]
                            i += 1
                        case [a, *_] if a in ANSI_BACK_CODE:
                            self.ansi_background = ANSI_BACK_CODE[a]
                            i += 1
                        case _:
                            i += 1

                last = match.end()
            html += self.wrapStyle(text[last:])
            self.insertHtml(html)

    def wrapStyle(self, text: str):
        styles = ["white-space:pre-wrap"]
        if self.ansi_reverse:
            styles.extend(
                [
                    f"background-color:{self.ansi_foreground}",
                    f"color:{self.ansi_background}",
                ]
            )
        else:
            styles.extend(
                [
                    f"background-color:{self.ansi_background}",
                    f"color:{self.ansi_foreground}",
                ]
            )
        if self.ansi_bold:
            styles.append("font-weight:bold")
        if self.ansi_italic:
            styles.append("font-style:italic")
        if self.ansi_underline:
            styles.append("text-decoration:underline")
        if self.ansi_strike:
            styles.append("text-decoration:line-through")
        return f'<span style="{';'.join(styles)}">{escape(text,quote=False).replace("\n","<br>")}</span>'


ANSI_FORE_CODE = {
    "30": "#000000",
    "31": "#800000",
    "32": "#008000",
    "33": "#808000",
    "34": "#000080",
    "35": "#800080",
    "36": "#008080",
    "37": "#c0c0c0",
    "90": "#808080",
    "91": "#ff0000",
    "92": "#00ff00",
    "93": "#ffff00",
    "94": "#0000ff",
    "95": "#ff00ff",
    "96": "#00ffff",
    "97": "#ffffff",
}
ANSI_BACK_CODE = {
    "40": "#000000",
    "41": "#800000",
    "42": "#008000",
    "43": "#808000",
    "44": "#000080",
    "45": "#800080",
    "46": "#008080",
    "47": "#c0c0c0",
    "100": "#808080",
    "101": "#ff0000",
    "102": "#00ff00",
    "103": "#ffff00",
    "104": "#0000ff",
    "105": "#ff00ff",
    "106": "#00ffff",
    "107": "#ffffff",
}
ANSI_256_CODE = {
    "0": "#000000",
    "1": "#800000",
    "2": "#008000",
    "3": "#808000",
    "4": "#000080",
    "5": "#800080",
    "6": "#008080",
    "7": "#c0c0c0",
    "8": "#808080",
    "9": "#ff0000",
    "10": "#00ff00",
    "11": "#ffff00",
    "12": "#0000ff",
    "13": "#ff00ff",
    "14": "#00ffff",
    "15": "#ffffff",
    "16": "#000000",
    "17": "#00005f",
    "18": "#000087",
    "19": "#0000af",
    "20": "#0000d7",
    "21": "#0000ff",
    "22": "#005f00",
    "23": "#005f5f",
    "24": "#005f87",
    "25": "#005faf",
    "26": "#005fd7",
    "27": "#005fff",
    "28": "#008700",
    "29": "#00875f",
    "30": "#008787",
    "31": "#0087af",
    "32": "#0087d7",
    "33": "#0087ff",
    "34": "#00af00",
    "35": "#00af5f",
    "36": "#00af87",
    "37": "#00afaf",
    "38": "#00afd7",
    "39": "#00afff",
    "40": "#00d700",
    "41": "#00d75f",
    "42": "#00d787",
    "43": "#00d7af",
    "44": "#00d7d7",
    "45": "#00d7ff",
    "46": "#00ff00",
    "47": "#00ff5f",
    "48": "#00ff87",
    "49": "#00ffaf",
    "50": "#00ffd7",
    "51": "#00ffff",
    "52": "#5f0000",
    "53": "#5f005f",
    "54": "#5f0087",
    "55": "#5f00af",
    "56": "#5f00d7",
    "57": "#5f00ff",
    "58": "#5f5f00",
    "59": "#5f5f5f",
    "60": "#5f5f87",
    "61": "#5f5faf",
    "62": "#5f5fd7",
    "63": "#5f5fff",
    "64": "#5f8700",
    "65": "#5f875f",
    "66": "#5f8787",
    "67": "#5f87af",
    "68": "#5f87d7",
    "69": "#5f87ff",
    "70": "#5faf00",
    "71": "#5faf5f",
    "72": "#5faf87",
    "73": "#5fafaf",
    "74": "#5fafd7",
    "75": "#5fafff",
    "76": "#5fd700",
    "77": "#5fd75f",
    "78": "#5fd787",
    "79": "#5fd7af",
    "80": "#5fd7d7",
    "81": "#5fd7ff",
    "82": "#5fff00",
    "83": "#5fff5f",
    "84": "#5fff87",
    "85": "#5fffaf",
    "86": "#5fffd7",
    "87": "#5fffff",
    "88": "#870000",
    "89": "#87005f",
    "90": "#870087",
    "91": "#8700af",
    "92": "#8700d7",
    "93": "#8700ff",
    "94": "#875f00",
    "95": "#875f5f",
    "96": "#875f87",
    "97": "#875faf",
    "98": "#875fd7",
    "99": "#875fff",
    "100": "#878700",
    "101": "#87875f",
    "102": "#878787",
    "103": "#8787af",
    "104": "#8787d7",
    "105": "#8787ff",
    "106": "#87af00",
    "107": "#87af5f",
    "108": "#87af87",
    "109": "#87afaf",
    "110": "#87afd7",
    "111": "#87afff",
    "112": "#87d700",
    "113": "#87d75f",
    "114": "#87d787",
    "115": "#87d7af",
    "116": "#87d7d7",
    "117": "#87d7ff",
    "118": "#87ff00",
    "119": "#87ff5f",
    "120": "#87ff87",
    "121": "#87ffaf",
    "122": "#87ffd7",
    "123": "#87ffff",
    "124": "#af0000",
    "125": "#af005f",
    "126": "#af0087",
    "127": "#af00af",
    "128": "#af00d7",
    "129": "#af00ff",
    "130": "#af5f00",
    "131": "#af5f5f",
    "132": "#af5f87",
    "133": "#af5faf",
    "134": "#af5fd7",
    "135": "#af5fff",
    "136": "#af8700",
    "137": "#af875f",
    "138": "#af8787",
    "139": "#af87af",
    "140": "#af87d7",
    "141": "#af87ff",
    "142": "#afaf00",
    "143": "#afaf5f",
    "144": "#afaf87",
    "145": "#afafaf",
    "146": "#afafd7",
    "147": "#afafff",
    "148": "#afd700",
    "149": "#afd75f",
    "150": "#afd787",
    "151": "#afd7af",
    "152": "#afd7d7",
    "153": "#afd7ff",
    "154": "#afff00",
    "155": "#afff5f",
    "156": "#afff87",
    "157": "#afffaf",
    "158": "#afffd7",
    "159": "#afffff",
    "160": "#d70000",
    "161": "#d7005f",
    "162": "#d70087",
    "163": "#d700af",
    "164": "#d700d7",
    "165": "#d700ff",
    "166": "#d75f00",
    "167": "#d75f5f",
    "168": "#d75f87",
    "169": "#d75faf",
    "170": "#d75fd7",
    "171": "#d75fff",
    "172": "#d78700",
    "173": "#d7875f",
    "174": "#d78787",
    "175": "#d787af",
    "176": "#d787d7",
    "177": "#d787ff",
    "178": "#d7af00",
    "179": "#d7af5f",
    "180": "#d7af87",
    "181": "#d7afaf",
    "182": "#d7afd7",
    "183": "#d7afff",
    "184": "#d7d700",
    "185": "#d7d75f",
    "186": "#d7d787",
    "187": "#d7d7af",
    "188": "#d7d7d7",
    "189": "#d7d7ff",
    "190": "#d7ff00",
    "191": "#d7ff5f",
    "192": "#d7ff87",
    "193": "#d7ffaf",
    "194": "#d7ffd7",
    "195": "#d7ffff",
    "196": "#ff0000",
    "197": "#ff005f",
    "198": "#ff0087",
    "199": "#ff00af",
    "200": "#ff00d7",
    "201": "#ff00ff",
    "202": "#ff5f00",
    "203": "#ff5f5f",
    "204": "#ff5f87",
    "205": "#ff5faf",
    "206": "#ff5fd7",
    "207": "#ff5fff",
    "208": "#ff8700",
    "209": "#ff875f",
    "210": "#ff8787",
    "211": "#ff87af",
    "212": "#ff87d7",
    "213": "#ff87ff",
    "214": "#ffaf00",
    "215": "#ffaf5f",
    "216": "#ffaf87",
    "217": "#ffafaf",
    "218": "#ffafd7",
    "219": "#ffafff",
    "220": "#ffd700",
    "221": "#ffd75f",
    "222": "#ffd787",
    "223": "#ffd7af",
    "224": "#ffd7d7",
    "225": "#ffd7ff",
    "226": "#ffff00",
    "227": "#ffff5f",
    "228": "#ffff87",
    "229": "#ffffaf",
    "230": "#ffffd7",
    "231": "#ffffff",
    "232": "#080808",
    "233": "#121212",
    "234": "#1c1c1c",
    "235": "#262626",
    "236": "#303030",
    "237": "#3a3a3a",
    "238": "#444444",
    "239": "#4e4e4e",
    "240": "#585858",
    "241": "#626262",
    "242": "#6c6c6c",
    "243": "#767676",
    "244": "#808080",
    "245": "#8a8a8a",
    "246": "#949494",
    "247": "#9e9e9e",
    "248": "#a8a8a8",
    "249": "#b2b2b2",
    "250": "#bcbcbc",
    "251": "#c6c6c6",
    "252": "#d0d0d0",
    "253": "#dadada",
    "254": "#e4e4e4",
    "255": "#eeeeee",
}
