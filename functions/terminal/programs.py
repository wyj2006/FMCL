import json
import os
from argparse import ArgumentParser, Namespace
from pprint import pprint

from PyQt6.QtCore import QCoreApplication
from termcolor import colored

import fmcllib.filesystem as fs
import fmcllib.utils as utils
from fmcllib.filesystem import fileinfo, listdir
from fmcllib.setting import SETTING_DEFAULT_PATH, Setting

translate = QCoreApplication.translate


def cd(args: list[str]):
    parser = ArgumentParser("cd")
    parser.add_argument("path")

    args = parser.parse_args(args)

    fs.current_dir = fileinfo(
        os.path.join(fs.current_dir, args.path).replace("\\", "/")
    ).unwrap()["path"]


def ls(args: list[str]):
    parser = ArgumentParser("ls")
    parser.add_argument("-n", "--show-native-paths", action="store_true", default=False)

    args = parser.parse_args(args)

    for i in listdir(fs.current_dir).unwrap():
        print(i)

        if not args.show_native_paths:
            continue

        for native_path in fileinfo(os.path.join(fs.current_dir, i)).unwrap_or(
            {"native_paths": []}
        )["native_paths"]:
            print(f"\t{colored(native_path,"dark_grey",attrs=["italic"])}")


def native(args: list[str]):
    parser = ArgumentParser("native")
    parser.add_argument("path")

    args = parser.parse_args(args)

    for native_path in fileinfo(os.path.join(fs.current_dir, args.path)).unwrap()[
        "native_paths"
    ]:
        print(native_path)


def mount(args: list[str]):
    parser = ArgumentParser("mount")
    parser.add_argument("target")
    parser.add_argument("source")

    args = parser.parse_args(args)

    fs.mount(
        os.path.join(fs.current_dir, args.target),
        os.path.join(fs.current_dir, args.source),
    ).unwrap()


def unmount(args: list[str]):
    parser = ArgumentParser("unmount")
    parser.add_argument("target")
    parser.add_argument("source")

    args = parser.parse_args(args)

    fs.unmount(
        os.path.join(fs.current_dir, args.target),
        os.path.join(fs.current_dir, args.source),
    ).unwrap()


def help(_args):
    print("\n".join(sorted(exports.keys())))


def quit(_args):
    utils.quit()


def restart(_args):
    utils.restart()


def settings(args: list[str]):
    def get(args: Namespace):
        if args.default:
            pprint(setting.get_default(args.key).unwrap())
        else:
            pprint(setting.get(args.key).unwrap())
        if args.attr and args.attr == True:
            pprint(setting.get_allattr(args.key).unwrap())
        elif args.attr:
            pprint(setting.get_attr(args.key, args.attr).unwrap())

    def set(args: Namespace):
        if args.key != None and args.key_value != None:
            setting.set(args.key, args.key_value).unwrap()
        if args.attr != None and args.attr_value != None:
            setting.set_attr(args.key, args.attr, args.attr_value).unwrap()

    parser = ArgumentParser("setting")
    parser.add_argument(
        "-p",
        "--setting-path",
        default=SETTING_DEFAULT_PATH,
        help=translate("Terminal", "设置文件路径"),
    )

    sub_parser = parser.add_subparsers(required=True)

    get_parser = sub_parser.add_parser("get")
    get_parser.add_argument("key")
    get_parser.add_argument(
        "--default",
        action="store_true",
        default=False,
        help=translate("Terminal", "获取默认值"),
    )
    get_parser.add_argument(
        "--attr",
        nargs="?",
        const=True,
        default=None,
        help=translate("Terminal", "获取属性值, 不指定属性则为全部属性"),
    )
    get_parser.set_defaults(handler=get)

    set_parser = sub_parser.add_parser("set")
    set_parser.add_argument("--key")
    set_parser.add_argument("--key-value", type=json.loads)
    set_parser.add_argument("--attr")
    set_parser.add_argument("--attr-value", type=json.loads)
    set_parser.set_defaults(handler=set)

    args = parser.parse_args(args)

    setting = Setting(args.setting_path)
    args.handler(args)


exports = {
    "cd": cd,
    "ls": ls,
    "native": native,
    "mount": mount,
    "unmount": unmount,
    "help": help,
    "quit": quit,
    "restart": restart,
    "settings": settings,
}
