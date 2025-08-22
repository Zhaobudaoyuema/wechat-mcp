import sys
import os
import time
from datetime import datetime
from typing import Annotated, List, Optional

import anyio
import click
from pydantic import Field

sys.path.append('.')

from mcp.server.fastmcp import FastMCP, Context
from pywxdump import *
import wxauto
from pywxdump.api.local_server import (
    get_wxinfo,
    init_last,
    init_key,
    get_real_time_msg,
    InitKeyRequest,
)
from pywxdump.api.utils import error9999, ls_loger, random_str, gc
from pywxdump.db import DBHandler
from pywxdump.db.utils import download_file, dat2img, timestamp2str
import logging

# 配置日志记录
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

# 全局变量
db = None
wx = None


def init(my_wxid=None):
    merge_path = ""
    wx_path = ""
    work_path = os.path.join(
        os.getcwd(), "wxdump_work"
    )  # 临时文件夹,用于存放图片等    # 全局变量
    if not os.path.exists(work_path):
        os.makedirs(work_path, exist_ok=True)
        print(f"[+] 创建临时文件夹：{work_path}")

    # 日志处理，写入到文件
    log_format = (
        "[{levelname[0]}] {asctime} [{name}:{levelno}] {pathname}:{lineno} {message}"
    )
    log_datefmt = "%Y-%m-%d %H:%M:%S"
    log_file_path = os.path.join(work_path, "wxdump.log")
    formatter = logging.Formatter(fmt=log_format, datefmt=log_datefmt, style="{")
    wx_core_logger = logging.getLogger("wx_core")
    db_prepare = logging.getLogger("db_prepare")

    conf_file = os.path.join(work_path, "conf_auto.json")  # 用于存放各种基础信息
    auto_setting = "auto_setting"
    env_file = os.path.join(work_path, ".env")  # 用于存放环境变量
    # set 环境变量
    os.environ["PYWXDUMP_WORK_PATH"] = work_path
    os.environ["PYWXDUMP_CONF_FILE"] = conf_file
    os.environ["PYWXDUMP_AUTO_SETTING"] = auto_setting

    with open(env_file, "w", encoding="utf-8") as f:
        f.write(f"PYWXDUMP_WORK_PATH = '{work_path}'\n")
        f.write(f"PYWXDUMP_CONF_FILE = '{conf_file}'\n")
        f.write(f"PYWXDUMP_AUTO_SETTING = '{auto_setting}'\n")

    if merge_path and os.path.exists(merge_path):
        my_wxid = my_wxid if my_wxid else "wxid_dbshow"
        gc.set_conf(my_wxid, "wxid", my_wxid)  # 初始化wxid
        gc.set_conf(my_wxid, "merge_path", merge_path)  # 初始化merge_path
        gc.set_conf(my_wxid, "wx_path", wx_path)  # 初始化wx_path
        db_config = {"key": my_wxid, "type": "sqlite", "path": merge_path}
        gc.set_conf(my_wxid, "db_config", db_config)  # 初始化db_config
        gc.set_conf(auto_setting, "last", my_wxid)  # 初始化last


def initialize_wechat(wxid=None):
    global db, wx
    
    # 获取微信信息
    wxinfos = get_wxinfo()["body"]
    if not wxinfos:
        print("微信未登陆...")
        raise TypeError('微信未登陆...')

    if wxid is not None:
        wx_info = next((x for x in wxinfos if x["wxid"] == wxid), None)
    else:
        wx_info = wxinfos[0]
        wxid = wx_info["wxid"]
        
    # 初始化微信
    init_info = init_last(wxid)["body"]
    key = wx_info["key"]
    wx_dir = wx_info["wx_dir"]
    is_init = init_info["is_init"]
    
    if not is_init:
        response = init_key(InitKeyRequest(wx_path=wx_dir, my_wxid=wxid, key=key))
        is_success = response["msg"] == "success"
        is_init = is_success
        if is_success:
            print("初始化成功...")
            
    assert is_init == True
    
    # 同步消息
    response = get_real_time_msg()
    is_success = response["msg"] == "success"
    merge_path = response["body"]
    assert is_success == True
    print("同步消息成功...")
    
    # 初始化数据库和微信接口
    db_config = {"key": wxid, "type": "sqlite", "path": merge_path}
    wx = wxauto.WeChat()
    db = DBHandler(db_config, wxid)
    
    return wxid


# Initialize FastMCP server
mcp = FastMCP("mcp-wechat-bot", stateless_http=True, json_response=True)


@mcp.tool()
async def sql_wechat_message(
    context: Context,
    sql: Annotated[
        str,
        Field(description="SQL query to execute")
    ],
) -> str:
    """
    Execute SQL query on WeChat messages
    """
    get_real_time_msg()
    res = db.execute(sql)
    print(str(res))
    return str(res)


@mcp.tool()
async def get_wechat_message(
    context: Context,
    is_room: Annotated[
        bool,
        Field(description="Whether the target is a chat room")
    ],
    name: Annotated[
        str,
        Field(description="Room name or user name")
    ],
    start_createtime: Annotated[
        Optional[str],
        Field(description="Start time (e.g., '2025-02-13 10:07')", default=None)
    ] = None,
    end_createtime: Annotated[
        Optional[str],
        Field(description="End time (e.g., '2025-02-13 10:07')", default=None)
    ] = None,
    start_index: Annotated[
        int,
        Field(description="Start index for pagination", default=0)
    ] = 0,
    page_size: Annotated[
        int,
        Field(description="Page size for pagination", default=500)
    ] = 500,
    content: Annotated[
        Optional[str],
        Field(description="Keyword to search for", default=None)
    ] = None,
) -> str:
    """
    Get WeChat messages with various filters
    """
    get_real_time_msg()
    start_timestamp = None
    end_timestamp = None
    
    if start_createtime and start_createtime.strip():
        start_timestamp = int(
            time.mktime(datetime.fromisoformat(start_createtime).timetuple())
        )
    
    if end_createtime and end_createtime.strip():
        end_timestamp = int(
            time.mktime(datetime.fromisoformat(end_createtime).timetuple())
        )

    session_list = db.get_session_list()
    session = next(
        (x for x in session_list.values() if x["strNickName"] == name), None
    )
    
    if not session:
        return "Session not found"
        
    wxid = session["wxid"]
    msgs = db.get_msg_list(
        wxids=[wxid],
        msg_type=1,
        start_index=start_index,
        page_size=page_size,
        start_createtime=start_timestamp,
        end_createtime=end_timestamp,
    )
    
    if page_size is None and len(msgs[0]) >= 500:
        _msgs = msgs
        while len(_msgs[0]) >= 500:
            start_index = start_index + 500
            _msgs = db.get_msg_list(
                wxids=[wxid],
                msg_type=1,
                start_index=start_index,
                page_size=500,
                start_createtime=start_timestamp,
                end_createtime=end_timestamp,
            )
            msgs = (msgs[0] + _msgs[0], list(set(msgs[1] + _msgs[1])))

    output = ""
    usersInfo = {}
    
    if not is_room:
        for wxid in msgs[1]:
            if wxid == "我":
                usersInfo[wxid] = wxid
            else:
                userInfo = session_list.get(wxid, {"strNickName": wxid})
                usersInfo[wxid] = userInfo["strNickName"]
    else:
        room = db.get_room_list(None, [wxid]).get(wxid, None)
        if room is None:
            return "Room not found"

        for wxid in msgs[1]:
            userinfo = room["wxid2userinfo"].get(wxid, None)
            if userinfo is None:
                usersInfo[wxid] = wxid
            else:
                usersInfo[wxid] = userinfo["nickname"]

    for msg in msgs[0]:
        if msg["is_sender"] == 0:
            output += f"[{usersInfo[msg['talker']]}] {msg['CreateTime']}\n{msg['msg']}\n\n---\n"
        else:
            output += f"[我] {msg['CreateTime']}\n{msg['msg']}\n\n---\n"
            
    return output


@mcp.tool()
async def get_last_wechat_message(
    context: Context,
    is_room: Annotated[
        bool,
        Field(description="Whether the target is a chat room")
    ],
    name: Annotated[
        str,
        Field(description="Room name or user name")
    ],
    msg_size: Annotated[
        int,
        Field(description="Number of messages to retrieve", default=50)
    ] = 50,
) -> str:
    """
    Get the most recent WeChat messages
    """
    get_real_time_msg()
    session_list = db.get_session_list()
    session = next(
        (x for x in session_list.values() if x["strNickName"] == name), None
    )
    
    if not session:
        return "Session not found"
        
    sql = (
        "select * from  (select "
        "localId,TalkerId,MsgSvrID,Type,SubType,CreateTime,IsSender,Sequence,StatusEx,FlagEx,Status,"
        "MsgSequence,StrContent,MsgServerSeq,StrTalker,DisplayContent,Reserved0,Reserved1,Reserved3,"
        "Reserved4,Reserved5,Reserved6,CompressContent,BytesExtra,BytesTrans,Reserved2,"
        "ROW_NUMBER() OVER (ORDER BY CreateTime ASC) AS id "
        "  from `MSG` where StrTalker = ? and Type = 1 order by Sequence desc limit ? ) order by Sequence"
    )
    res = db.execute(sql, (session["wxid"], msg_size))
    output = ""
    
    if not is_room:
        if session["wxid"].endswith("@chatroom"):
            return "This session is a chatroom"
            
        for msg in res:
            msg_detail = db.get_msg_detail(msg)
            content = msg_detail["msg"]
            createTime = msg_detail["CreateTime"]
            if msg_detail["is_sender"] == 0:
                output += f"[{session['nickname']}] {createTime}\n{content}\n\n---\n"
            else:
                output += f"[我] {createTime}\n{content}\n\n---\n"
    else:
        if not session["wxid"].endswith("@chatroom"):
            return "This session is not a chatroom"
            
        roomid = session["wxid"]
        room = db.get_room_list(None, [roomid]).get(roomid, None)
        if room is None:
            return "Room not found"

        for msg in res:
            msg_detail = db.get_msg_detail(msg)
            userinfo = room["wxid2userinfo"].get(msg_detail["talker"], {"nickname": msg_detail["talker"]})
            createTime = msg_detail["CreateTime"]
            content = msg_detail["msg"]
            if msg_detail["is_sender"] == 0:
                output += f"[{userinfo['nickname']}] {createTime}\n{content}\n\n---\n"
            else:
                output += f"[我] {createTime}\n{content}\n\n---\n"

    return output


@mcp.tool()
async def send_wechat_message(
    context: Context,
    who: Annotated[
        str,
        Field(description="Recipient name")
    ],
    content: Annotated[
        Optional[str],
        Field(description="Message content", default=None)
    ] = None,
    files: Annotated[
        Optional[List[str]],
        Field(description="List of file paths to send", default=None)
    ] = None,
) -> str:
    """
    Send a message via WeChat
    """
    if content is None and (not files or len(files) == 0):
        return "Missing required argument 'content' or 'files'"

    if content is not None:
        wx.SendMsg(content, who)

    if files and len(files) > 0:
        wx.SendFiles(filepath=files, who=who)
        
    return "Message sent successfully"

def main() -> int:
    # 初始化环境
    init(my_wxid=None)
    
    # 初始化微信
    initialize_wechat()
    
    # 运行MCP服务器
    mcp.run(transport="streamable-http")
    
    return 0


if __name__ == "__main__":
    main()
