#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B站UP主评论监控脚本
功能：监控UP主在自身视频/动态评论区的发言
基于bilibili-api-python库实现
"""

import asyncio
import json
import logging
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from bilibili_api import comment, user, Credential, dynamic
from bilibili_api.exceptions import NetworkException, ApiException, ResponseCodeException

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('up_comment_monitor.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


class CommentStore:
    """
    已处理评论存储类
    负责存储和管理已处理的评论ID，实现去重
    """
    
    def __init__(self, storage_file: str = 'processed_comments.json'):
        """
        初始化评论存储
        
        Args:
            storage_file: 存储文件路径
        """
        self.storage_file = storage_file
        self.processed_comments: Set[int] = set()
        self._load_from_file()
    
    def _load_from_file(self):
        """
        从文件加载已处理的评论ID
        """
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.processed_comments = set(data.get('comments', []))
                    logger.info(f"从文件加载了 {len(self.processed_comments)} 条已处理评论")
            except Exception as e:
                logger.error(f"加载评论存储文件失败: {str(e)}")
                self.processed_comments = set()
        else:
            logger.info("未找到已有的评论存储文件，将创建新文件")
    
    def _save_to_file(self):
        """
        保存已处理的评论ID到文件
        """
        try:
            # 为了防止文件过大，只保存最近的10000条评论
            recent_comments = list(self.processed_comments)[-10000:]
            data = {
                'last_update': datetime.now().isoformat(),
                'comments': recent_comments
            }
            
            with open(self.storage_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                
            logger.debug(f"已保存 {len(recent_comments)} 条已处理评论到文件")
        except Exception as e:
            logger.error(f"保存评论存储文件失败: {str(e)}")
    
    def is_processed(self, comment_id: int) -> bool:
        """
        检查评论是否已处理
        
        Args:
            comment_id: 评论ID
            
        Returns:
            是否已处理
        """
        return comment_id in self.processed_comments
    
    def mark_processed(self, comment_id: int, save_immediately: bool = False):
        """
        标记评论为已处理
        
        Args:
            comment_id: 评论ID
            save_immediately: 是否立即保存到文件
        """
        self.processed_comments.add(comment_id)
        if save_immediately:
            self._save_to_file()
    
    def mark_batch_processed(self, comment_ids: List[int]):
        """
        批量标记评论为已处理并保存
        
        Args:
            comment_ids: 评论ID列表
        """
        for comment_id in comment_ids:
            self.processed_comments.add(comment_id)
        self._save_to_file()


class Notifier:
    """
    通知器类
    负责发送通知，支持控制台输出和Webhook
    """
    
    def __init__(self, webhook_url: str = None):
        """
        初始化通知器
        
        Args:
            webhook_url: Webhook URL（可选）
        """
        self.webhook_url = webhook_url
    
    def notify_console(self, up_name: str, content: str, post_link: str, post_title: str, comment_time: str):
        """
        通过控制台发送通知
        
        Args:
            up_name: UP主名称
            content: 评论内容
            post_link: 稿件链接
            post_title: 稿件标题
            comment_time: 评论时间
        """
        notification = f"""
{'='*60}
🔔 检测到UP主新评论！
{'='*60}
UP主名称: {up_name}
评论时间: {comment_time}
评论内容:
{content}

稿件标题: {post_title}
稿件链接: {post_link}
{'='*60}
"""
        print(notification)
        logger.info(f"检测到UP主新评论: {up_name} - {content[:50] if len(content) > 50 else content}")
    
    async def notify_webhook(self, up_name: str, content: str, post_link: str, post_title: str, comment_time: str) -> bool:
        """
        通过Webhook发送通知
        
        Args:
            up_name: UP主名称
            content: 评论内容
            post_link: 稿件链接
            post_title: 稿件标题
            comment_time: 评论时间
            
        Returns:
            是否发送成功
        """
        if not self.webhook_url:
            return False
        
        import aiohttp
        
        # 构建通知数据
        # 这里以钉钉机器人格式为例，实际使用中可根据Webhook类型调整
        data = {
            "msgtype": "markdown",
            "markdown": {
                "title": f"UP主 {up_name} 发布新评论",
                "text": f"## 🔔 检测到UP主新评论\n\n"
                        f"**UP主名称**: {up_name}\n\n"
                        f"**评论时间**: {comment_time}\n\n"
                        f"**评论内容**:\n{content}\n\n"
                        f"**稿件标题**: {post_title}\n\n"
                        f"**稿件链接**: [点击查看]({post_link})"
            }
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=data,
                    headers={'Content-Type': 'application/json'}
                ) as response:
                    if response.status == 200:
                        logger.info("Webhook通知发送成功")
                        return True
                    else:
                        logger.warning(f"Webhook通知发送失败，状态码: {response.status}")
                        return False
        except Exception as e:
            logger.error(f"Webhook通知发送异常: {str(e)}")
            return False
    
    async def notify(self, up_name: str, content: str, post_link: str, post_title: str, comment_time: str):
        """
        发送通知（控制台 + Webhook）
        
        Args:
            up_name: UP主名称
            content: 评论内容
            post_link: 稿件链接
            post_title: 稿件标题
            comment_time: 评论时间
        """
        # 先发送控制台通知
        self.notify_console(up_name, content, post_link, post_title, comment_time)
        
        # 如果配置了Webhook，同时发送Webhook通知
        if self.webhook_url:
            await self.notify_webhook(up_name, content, post_link, post_title, comment_time)


class UPCommentMonitor:
    """
    UP主评论监控器类
    核心监控逻辑
    """
    
    def __init__(self, uid: int, check_interval: int = 300, request_delay: float = 1.0, 
                 webhook_url: str = None, storage_file: str = 'processed_comments.json',
                 credential: Credential = None):
        """
        初始化监控器
        
        Args:
            uid: 要监控的UP主UID
            check_interval: 检查间隔（秒），默认5分钟
            request_delay: API请求延迟（秒），用于频率控制
            webhook_url: Webhook通知URL（可选）
            storage_file: 已处理评论存储文件路径
            credential: B站认证信息（可选，用于提高请求成功率）
        """
        self.uid = uid
        self.check_interval = check_interval
        self.request_delay = request_delay
        self.credential = credential
        self.comment_store = CommentStore(storage_file=storage_file)
        self.notifier = Notifier(webhook_url=webhook_url)
        self.up_name = None
        self.is_running = False
        self.last_request_time = 0.0
    
    async def _rate_limit(self):
        """
        频率控制：确保两次请求之间有足够的延迟
        """
        current_time = time.time()
        time_since_last_request = current_time - self.last_request_time
        if time_since_last_request < self.request_delay:
            await asyncio.sleep(self.request_delay - time_since_last_request)
        self.last_request_time = time.time()
    
    async def _get_up_name(self) -> str:
        """
        获取UP主名称
        
        Returns:
            UP主名称
        """
        if self.up_name:
            return self.up_name
        
        try:
            await self._rate_limit()
            user_info = await user.get_user_info(self.uid, credential=self.credential)
            if user_info:
                self.up_name = user_info.get('name', f'UID:{self.uid}')
            else:
                self.up_name = f'UID:{self.uid}'
        except Exception as e:
            logger.error(f"获取UP主信息失败: {str(e)}")
            self.up_name = f'UID:{self.uid}'
        
        return self.up_name
    
    async def _get_user_videos(self) -> List[Dict]:
        """
        获取用户投稿视频列表
        
        Returns:
            视频列表
        """
        videos = []
        try:
            await self._rate_limit()
            # 获取用户投稿视频
            # 使用 get_videos 方法
            video_list = await user.get_videos(
                uid=self.uid,
                credential=self.credential,
                ps=30  # 每次获取30个视频
            )
            
            if video_list and 'list' in video_list and 'vlist' in video_list['list']:
                for video in video_list['list']['vlist']:
                    videos.append({
                        'type': 'video',
                        'aid': video.get('aid'),
                        'bvid': video.get('bvid'),
                        'title': video.get('title', '未知标题'),
                        'description': video.get('description', ''),
                        'created': video.get('created'),
                        'link': f"https://www.bilibili.com/video/{video.get('bvid', '')}"
                    })
                logger.info(f"获取到 {len(videos)} 个视频")
        except NetworkException as e:
            logger.error(f"网络错误，获取视频列表失败: {str(e)}")
        except ApiException as e:
            logger.error(f"API错误，获取视频列表失败: {str(e)}, 错误码: {e.code}")
        except Exception as e:
            logger.error(f"获取视频列表时发生未知错误: {str(e)}")
        
        return videos
    
    async def _get_user_dynamics(self) -> List[Dict]:
        """
        获取用户动态列表
        
        Returns:
            动态列表
        """
        dynamics = []
        try:
            await self._rate_limit()
            # 获取用户动态
            # 使用 get_dynamics 方法
            dynamic_list = await user.get_dynamics(
                uid=self.uid,
                credential=self.credential
            )
            
            if dynamic_list and 'cards' in dynamic_list:
                for card in dynamic_list['cards']:
                    # 解析动态数据
                    desc = card.get('desc', {})
                    dynamic_id = desc.get('dynamic_id_str', '')
                    timestamp = desc.get('timestamp', 0)
                    
                    # 尝试获取动态内容
                    content = ''
                    try:
                        card_data = json.loads(card.get('card', '{}'))
                        if 'item' in card_data and 'content' in card_data['item']:
                            content = card_data['item']['content']
                        elif 'title' in card_data:
                            content = card_data['title']
                    except json.JSONDecodeError:
                        content = desc.get('type', '动态')
                    
                    dynamics.append({
                        'type': 'dynamic',
                        'id': dynamic_id,
                        'title': content[:50] + '...' if len(content) > 50 else content,
                        'description': content,
                        'created': timestamp,
                        'link': f"https://t.bilibili.com/{dynamic_id}"
                    })
                logger.info(f"获取到 {len(dynamics)} 条动态")
        except NetworkException as e:
            logger.error(f"网络错误，获取动态列表失败: {str(e)}")
        except ApiException as e:
            logger.error(f"API错误，获取动态列表失败: {str(e)}, 错误码: {e.code}")
        except Exception as e:
            logger.error(f"获取动态列表时发生未知错误: {str(e)}")
        
        return dynamics
    
    async def _check_video_comments(self, video: Dict) -> List[Dict]:
        """
        检查视频下的评论，找出UP主的评论
        
        Args:
            video: 视频信息
            
        Returns:
            UP主的评论列表
        """
        up_comments = []
        aid = video.get('aid')
        bvid = video.get('bvid')
        
        if not aid and not bvid:
            return up_comments
        
        try:
            await self._rate_limit()
            
            # 使用懒加载接口获取评论
            # 确定oid，视频评论的oid就是aid
            oid = aid if aid else 0
            
            # 对于视频，type_ 是 VIDEO
            comments_response = await comment.get_comments_lazy(
                oid=oid,
                type_=comment.CommentResourceType.VIDEO,
                pn=1,
                ps=50,  # 每次获取50条评论
                credential=self.credential
            )
            
            if comments_response and 'replies' in comments_response and comments_response['replies']:
                for reply in comments_response['replies']:
                    await self._process_comment(
                        reply=reply,
                        up_comments=up_comments,
                        post_title=video.get('title', '未知视频'),
                        post_link=video.get('link', '')
                    )
            
            # 检查是否有更多评论
            cursor = comments_response.get('cursor', {}) if comments_response else {}
            has_more = not cursor.get('is_end', True)
            current_page = 2
            
            # 最多检查3页评论，避免请求过多
            max_pages = 3
            while has_more and current_page <= max_pages:
                await self._rate_limit()
                try:
                    comments_response = await comment.get_comments_lazy(
                        oid=oid,
                        type_=comment.CommentResourceType.VIDEO,
                        pn=current_page,
                        ps=50,
                        credential=self.credential
                    )
                    
                    if comments_response and 'replies' in comments_response and comments_response['replies']:
                        for reply in comments_response['replies']:
                            await self._process_comment(
                                reply=reply,
                                up_comments=up_comments,
                                post_title=video.get('title', '未知视频'),
                                post_link=video.get('link', '')
                            )
                    
                    cursor = comments_response.get('cursor', {}) if comments_response else {}
                    has_more = not cursor.get('is_end', True)
                    current_page += 1
                    
                except Exception as e:
                    logger.warning(f"获取视频第 {current_page} 页评论时出错: {str(e)}")
                    break
                
        except NetworkException as e:
            logger.error(f"网络错误，获取视频评论失败: {str(e)}")
        except ResponseCodeException as e:
            # 403等错误，可能是视频不存在或权限问题
            logger.warning(f"获取视频评论时返回错误码: {e.code}, 视频: {video.get('title', '未知')}")
        except ApiException as e:
            logger.error(f"API错误，获取视频评论失败: {str(e)}, 错误码: {e.code}")
        except Exception as e:
            logger.error(f"获取视频评论时发生未知错误: {str(e)}")
        
        return up_comments
    
    async def _check_dynamic_comments(self, dynamic_post: Dict) -> List[Dict]:
        """
        检查动态下的评论，找出UP主的评论
        
        Args:
            dynamic_post: 动态信息
            
        Returns:
            UP主的评论列表
        """
        up_comments = []
        dynamic_id = dynamic_post.get('id')
        
        if not dynamic_id:
            return up_comments
        
        try:
            # 转换为整数
            oid = int(dynamic_id)
            
            await self._rate_limit()
            
            # 对于动态，type_ 是 DYNAMIC
            comments_response = await comment.get_comments_lazy(
                oid=oid,
                type_=comment.CommentResourceType.DYNAMIC,
                pn=1,
                ps=50,  # 每次获取50条评论
                credential=self.credential
            )
            
            if comments_response and 'replies' in comments_response and comments_response['replies']:
                for reply in comments_response['replies']:
                    await self._process_comment(
                        reply=reply,
                        up_comments=up_comments,
                        post_title=dynamic_post.get('title', '未知动态'),
                        post_link=dynamic_post.get('link', '')
                    )
            
            # 检查是否有更多评论
            cursor = comments_response.get('cursor', {}) if comments_response else {}
            has_more = not cursor.get('is_end', True)
            current_page = 2
            
            # 最多检查3页评论，避免请求过多
            max_pages = 3
            while has_more and current_page <= max_pages:
                await self._rate_limit()
                try:
                    comments_response = await comment.get_comments_lazy(
                        oid=oid,
                        type_=comment.CommentResourceType.DYNAMIC,
                        pn=current_page,
                        ps=50,
                        credential=self.credential
                    )
                    
                    if comments_response and 'replies' in comments_response and comments_response['replies']:
                        for reply in comments_response['replies']:
                            await self._process_comment(
                                reply=reply,
                                up_comments=up_comments,
                                post_title=dynamic_post.get('title', '未知动态'),
                                post_link=dynamic_post.get('link', '')
                            )
                    
                    cursor = comments_response.get('cursor', {}) if comments_response else {}
                    has_more = not cursor.get('is_end', True)
                    current_page += 1
                    
                except Exception as e:
                    logger.warning(f"获取动态第 {current_page} 页评论时出错: {str(e)}")
                    break
                
        except NetworkException as e:
            logger.error(f"网络错误，获取动态评论失败: {str(e)}")
        except ResponseCodeException as e:
            # 403等错误，可能是动态不存在或权限问题
            logger.warning(f"获取动态评论时返回错误码: {e.code}, 动态: {dynamic_post.get('title', '未知')}")
        except ApiException as e:
            logger.error(f"API错误，获取动态评论失败: {str(e)}, 错误码: {e.code}")
        except Exception as e:
            logger.error(f"获取动态评论时发生未知错误: {str(e)}")
        
        return up_comments
    
    async def _process_comment(self, reply: Dict, up_comments: List, post_title: str, post_link: str):
        """
        处理单条评论，检查是否是UP主的评论
        
        Args:
            reply: 评论数据
            up_comments: UP主评论列表（用于添加结果）
            post_title: 稿件标题
            post_link: 稿件链接
        """
        # 提取评论信息
        comment_id = reply.get('rpid', 0)
        if not comment_id:
            return
        
        # 获取评论者mid
        # mid可能在reply的根级别，或者在member对象中
        commenter_mid = reply.get('mid', 0)
        if not commenter_mid and 'member' in reply:
            commenter_mid = reply['member'].get('mid', 0)
        
        # 检查是否是UP主的评论
        if commenter_mid == self.uid:
            # 检查是否已处理
            if not self.comment_store.is_processed(comment_id):
                # 提取评论内容
                content = ''
                if 'content' in reply:
                    if isinstance(reply['content'], dict):
                        content = reply['content'].get('message', '')
                    else:
                        content = reply['content']
                
                # 提取评论时间
                ctime = reply.get('ctime', 0)
                comment_time = datetime.fromtimestamp(ctime).strftime('%Y-%m-%d %H:%M:%S') if ctime else '未知时间'
                
                up_comments.append({
                    'id': comment_id,
                    'content': content,
                    'time': comment_time,
                    'post_title': post_title,
                    'post_link': post_link
                })
        
        # 检查子评论（回复）
        if 'replies' in reply and reply['replies']:
            for sub_reply in reply['replies']:
                await self._process_comment(
                    reply=sub_reply,
                    up_comments=up_comments,
                    post_title=post_title,
                    post_link=post_link
                )
    
    async def _single_check(self):
        """
        执行单次检查
        """
        logger.info(f"开始执行第 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} 次检查")
        
        # 获取UP主名称
        up_name = await self._get_up_name()
        logger.info(f"监控UP主: {up_name} (UID: {self.uid})")
        
        # 获取最近的投稿
        videos = await self._get_user_videos()
        dynamics = await self._get_user_dynamics()
        
        all_posts = videos + dynamics
        logger.info(f"共获取到 {len(all_posts)} 个最近投稿")
        
        # 检查每个投稿的评论
        all_new_up_comments = []
        
        # 检查视频评论
        for video in videos:
            up_comments = await self._check_video_comments(video)
            if up_comments:
                all_new_up_comments.extend(up_comments)
                logger.info(f"在视频 '{video.get('title', '未知标题')}' 中发现 {len(up_comments)} 条UP主新评论")
            
            # 稍微延迟一下，避免请求过快
            await asyncio.sleep(0.5)
        
        # 检查动态评论
        for dynamic_post in dynamics:
            up_comments = await self._check_dynamic_comments(dynamic_post)
            if up_comments:
                all_new_up_comments.extend(up_comments)
                logger.info(f"在动态 '{dynamic_post.get('title', '未知标题')}' 中发现 {len(up_comments)} 条UP主新评论")
            
            # 稍微延迟一下，避免请求过快
            await asyncio.sleep(0.5)
        
        # 处理发现的新评论
        if all_new_up_comments:
            # 按时间排序
            all_new_up_comments.sort(key=lambda x: x.get('time', ''))
            
            # 发送通知
            for comment in all_new_up_comments:
                await self.notifier.notify(
                    up_name=up_name,
                    content=comment['content'],
                    post_link=comment['post_link'],
                    post_title=comment['post_title'],
                    comment_time=comment['time']
                )
            
            # 标记为已处理
            comment_ids = [comment['id'] for comment in all_new_up_comments]
            self.comment_store.mark_batch_processed(comment_ids)
            
            logger.info(f"本次检查共发现并处理 {len(all_new_up_comments)} 条UP主新评论")
        else:
            logger.info("本次检查未发现UP主的新评论")
    
    async def start(self):
        """
        启动监控器
        """
        self.is_running = True
        logger.info(f"UP主评论监控器已启动，监控UID: {self.uid}")
        logger.info(f"检查间隔: {self.check_interval} 秒")
        
        try:
            while self.is_running:
                try:
                    await self._single_check()
                except Exception as e:
                    logger.error(f"检查过程中出现异常: {str(e)}")
                    logger.exception("详细错误信息:")
                
                # 等待下一次检查
                if self.is_running:
                    logger.info(f"等待 {self.check_interval} 秒后进行下一次检查...")
                    await asyncio.sleep(self.check_interval)
        except asyncio.CancelledError:
            logger.info("监控器收到取消信号")
        finally:
            await self.stop()
    
    async def stop(self):
        """
        停止监控器
        """
        self.is_running = False
        logger.info("UP主评论监控器已停止")


async def main():
    """
    主函数
    """
    print("="*60)
    print("B站UP主评论监控脚本")
    print("="*60)
    
    # 获取用户输入
    try:
        uid_input = input("请输入要监控的UP主UID: ").strip()
        if not uid_input.isdigit():
            print("错误: UID必须是数字")
            return
        
        uid = int(uid_input)
        
        # 检查间隔
        check_interval_input = input("请输入检查间隔（秒，默认300秒/5分钟）: ").strip()
        check_interval = int(check_interval_input) if check_interval_input.isdigit() else 300
        
        # Webhook URL（可选）
        webhook_url = input("请输入Webhook通知URL（可选，直接回车跳过）: ").strip()
        if not webhook_url:
            webhook_url = None
        
        # 是否使用认证信息（可选）
        use_credential = input("是否使用Cookie认证信息？(y/n，默认n): ").strip().lower()
        credential = None
        if use_credential == 'y':
            print("请输入Cookie信息（从浏览器中获取）:")
            sessdata = input("SESSDATA: ").strip()
            bili_jct = input("bili_jct: ").strip()
            
            if sessdata and bili_jct:
                credential = Credential(
                    sessdata=sessdata,
                    bili_jct=bili_jct
                )
                print("认证信息已设置")
            else:
                print("认证信息不完整，将不使用认证")
        
    except KeyboardInterrupt:
        print("\n用户取消输入")
        return
    
    # 创建监控器并启动
    monitor = UPCommentMonitor(
        uid=uid,
        check_interval=check_interval,
        request_delay=1.0,  # 请求延迟1秒，用于频率控制
        webhook_url=webhook_url,
        credential=credential
    )
    
    try:
        await monitor.start()
    except KeyboardInterrupt:
        print("\n收到停止信号，正在停止监控器...")
        await monitor.stop()


if __name__ == "__main__":
    # 运行主函数
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n程序已停止")
