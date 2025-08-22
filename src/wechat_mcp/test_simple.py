import os
import sys
import asyncio

# 将父目录添加到系统路径以便导入
sys.path.append('.')

# 从fast_server_new.py导入函数和全局变量
from fast_server_new import (
    init,
    initialize_wechat,
    sql_wechat_message,
    get_wechat_message,
    get_last_wechat_message,
    send_wechat_message,
    Context
)

class TestContext:
    """用于测试的简单Context类"""
    def __init__(self):
        pass


async def test_sql():
    """测试sql_wechat_message函数"""
    context = TestContext()
    
    # 简单查询获取消息数量
    sql = "SELECT COUNT(*) FROM MSG WHERE Type = 1"
    result = await sql_wechat_message(None, sql)
    print(f"消息总数: {result}")
    
    # 查询最近的消息
    sql = "SELECT CreateTime, StrContent FROM MSG WHERE Type = 1 ORDER BY CreateTime DESC LIMIT 3"
    result = await sql_wechat_message(None, sql)
    print(f"最近的消息: {result}")


async def test_get_messages(name, is_room=False):
    """测试get_wechat_message函数"""
    context = TestContext()
    
    result = await get_wechat_message(
        None,
        is_room=is_room,
        name=name,
        page_size=5  # 限制返回5条消息用于测试
    )
    
    print(f"来自{'群聊' if is_room else '用户'} {name} 的消息:\n{result}")


async def test_get_last_messages(name, is_room=False):
    """测试get_last_wechat_message函数"""
    
    result = await get_last_wechat_message(
        None,
        is_room=is_room,
        name=name,
        msg_size=3  # 只获取3条最新消息用于测试
    )
    
    print(f"来自{'群聊' if is_room else '用户'} {name} 的最新消息:\n{result}")


async def test_send_message(name, message):
    """测试send_wechat_message函数"""
    context = TestContext()
    
    result = await send_wechat_message(
        None,
        who=name,
        content=message
    )
    
    print(f"消息已发送给 {name}: {result}")


async def main():
    """运行所有测试的主函数"""
    # 初始化环境
    print("正在初始化环境...")
    init()
    
    # 初始化微信
    print("正在初始化微信...")
    wxid = initialize_wechat()
    print(f"微信已初始化，wxid: {wxid}")
    
    # 获取测试输入
    print("\n请输入要测试的联系人或群聊名称:")
    name = input("名称: ")
    is_room = input("这是一个群聊吗? (y/n): ").lower() == 'y'
    
    # 测试SQL函数
    print("\n--- 测试SQL查询 ---")
    await test_sql()
    
    # 测试get_messages函数
    print("\n--- 测试get_wechat_message ---")
    await test_get_messages(name, is_room)
    
    # 测试get_last_messages函数
    print("\n--- 测试get_last_wechat_message ---")
    await test_get_last_messages(name, is_room)
    
    # 测试send_message函数(可选)
    send = input("\n是否要测试发送消息? (y/n): ")
    if send.lower() == 'y':
        message = input("请输入要发送的消息: ")
        print("\n--- 测试send_wechat_message ---")
        await test_send_message(name, message)
    
    print("\n所有测试已完成。")


if __name__ == "__main__":
    # 运行主函数
    asyncio.run(main())
