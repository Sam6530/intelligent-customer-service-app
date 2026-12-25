"""Create the first administrator in the configured installation."""
from getpass import getpass
import argparse
import os

from app.core.database import get_engine
from identity.security import hash_password
from identity.store import DuplicateLogin, IdentityStore


def main():
    parser = argparse.ArgumentParser(description="创建管理员账户")
    parser.add_argument("--username", help="管理员账号，也可通过 ICS_ADMIN_USERNAME 设置")
    args = parser.parse_args()
    supplied_username = args.username if args.username is not None else os.environ.get("ICS_ADMIN_USERNAME")
    username = (supplied_username if supplied_username is not None else input("管理员账号：")).strip()
    if not username:
        raise SystemExit("请填写管理员账号。")
    from identity.http import Login
    password = os.environ.get("ICS_ADMIN_PASSWORD")
    if password is None:
        password = getpass("管理员密码：")
        if password != getpass("确认密码："):
            raise SystemExit("两次密码输入需一致。")
    if not 8 <= len(password) <= 128 or "\r" in password or "\n" in password:
        raise SystemExit("密码需为 8 至 128 个字符，且不能包含换行符。")
    Login(username=username, password=password)
    try:
        IdentityStore(get_engine()).create_user(username, "系统管理员", hash_password(password), roles=("admin",))
    except DuplicateLogin:
        raise SystemExit("该账号已存在。") from None
    print("管理员已创建。")


if __name__ == "__main__":
    main()
