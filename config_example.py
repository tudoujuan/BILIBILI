#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B站UP主评论监控脚本 - 配置示例
"""

import os
from bilibili_api import Credential

# ==================== 配置选项 ====================

# 要监控的UP主UID
UP_UID = 123456789  # 替换为实际的UP主UID

# 检查间隔（秒），默认5分钟
CHECK_INTERVAL = 300

# API请求延迟（秒），用于频率控制，建议不小于1秒
REQUEST_DELAY = 1.0

# Webhook通知URL（可选）
# 支持钉钉、企业微信、飞书等Webhook
# 格式示例: "https://oapi.dingtalk.com/robot/send?access_token=xxx"
WEBHOOK_URL = None  # 或者填入你的Webhook URL

# 已处理评论存储文件路径
STORAGE_FILE = 'processed_comments.json'

# ==================== 认证信息（可选但推荐） ====================
# 注意：
# 1. 公开接口可以不使用认证，但可能会有频率限制
# 2. 登录后的Cookie可以提高请求成功率和频率限制
# 3. 如何获取Cookie：
#    - 登录B站后，按F12打开开发者工具
#    - 切换到Network标签，刷新页面
#    - 找到任意请求，在Request Headers中找到Cookie
#    - 从中提取SESSDATA和bili_jct的值

# 方式1：直接填入（不推荐，敏感信息硬编码）
# SESSDATA = "你的SESSDATA值"
# BILI_JCT = "你的bili_jct值"

# 方式2：从环境变量读取（推荐）
# 在运行脚本前设置环境变量：
# Windows: set BILI_SESSDATA=xxx && set BILI_BILI_JCT=xxx
# Linux/Mac: export BILI_SESSDATA=xxx && export BILI_BILI_JCT=xxx
SESSDATA = os.getenv('BILI_SESSDATA', '')
BILI_JCT = os.getenv('BILI_BILI_JCT', '')

# 创建Credential对象
credential = None
if SESSDATA and BILI_JCT:
    credential = Credential(
        sessdata=SESSDATA,
        bili_jct=BILI_JCT
    )

# ==================== 使用示例 ====================
"""
# 方式1：直接运行主脚本
python up_comment_monitor.py

# 方式2：在代码中直接使用
from up_comment_monitor import UPCommentMonitor
import asyncio

async def main():
    monitor = UPCommentMonitor(
        uid=UP_UID,
        check_interval=CHECK_INTERVAL,
        request_delay=REQUEST_DELAY,
        webhook_url=WEBHOOK_URL,
        storage_file=STORAGE_FILE,
        credential=credential
    )
    
    await monitor.start()

if __name__ == "__main__":
    asyncio.run(main())
"""

# ==================== 常见问题 ====================
"""
Q1: 为什么需要Cookie认证？
A1: B站的部分API需要登录状态才能访问，而且未登录状态下的请求频率限制更严格。
    使用Cookie认证可以提高请求成功率和稳定性。

Q2: Cookie会过期吗？
A2: 是的，B站的Cookie会定期过期。当Cookie过期时，需要重新获取。

Q3: 如何获取UP主的UID？
A3: 方法1：进入UP主主页，URL中的数字就是UID
    例如：https://space.bilibili.com/123456789，UID就是123456789
    方法2：在UP主主页，点击头像下方的"更多"，选择"复制UID"

Q4: 检查间隔设置多少合适？
A4: 建议设置为300秒（5分钟）以上，避免请求过于频繁被限流。
    如果监控的UP主活跃度不高，可以适当延长间隔。

Q5: 支持同时监控多个UP主吗？
A5: 当前版本一次只能监控一个UP主。如果需要监控多个，可以：
    1. 运行多个脚本实例，每个实例监控一个UP主
    2. 或者修改代码，将uid改为列表，循环检查

Q6: 如何添加自定义的通知方式？
A6: 修改Notifier类，添加新的notify_xxx方法，然后在notify方法中调用。
    例如添加邮件通知、Telegram通知等。

Q7: 为什么有些评论没有被检测到？
A7: 可能的原因：
    1. 评论是在脚本启动前发布的
    2. 评论存在于更早的评论页中（脚本默认只检查前3页）
    3. 请求频率过高被限流，导致部分请求失败
    4. 评论被删除或隐藏

Q8: 如何重置已处理的评论记录？
A8: 删除processed_comments.json文件即可。下次运行时会重新开始检查。

Q9: 脚本支持哪些类型的内容？
A9: 当前支持：
    1. 视频投稿的评论
    2. 动态的评论
    不支持：专栏文章、番剧等其他类型的内容

Q10: 如何处理错误和异常？
A10: 脚本已经包含了基本的异常处理，主要的错误类型包括：
     - NetworkException: 网络错误
     - ApiException: API返回错误
     - ResponseCodeException: 特定的错误码（如403、429等）
     所有错误都会记录到日志文件中，可以查看up_comment_monitor.log了解详细信息。
"""
