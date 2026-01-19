# debug.py - 热点话题分析系统调试专用版
# 功能：独立测试主题提取逻辑，无需启动 Flask

import jieba.analyse
from collections import defaultdict
import re
import traceback

# ========== 数据库连接函数 ==========
def get_db_connection():
    import pymysql
    return pymysql.connect(
        host='localhost',
        user='root',
        password='12345678',
        database='meidi_data',
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor
    )

# ================== 开始主程序 ==================
def main():
    print("🔍 开始调试热点话题分析系统...\n")

    # === 高级主题映射表（持续优化中）===
    keyword_to_topic = {
        # --- 冰箱相关 ---
        '制冷': '冰箱不制冷',
        '冷藏室': '冰箱不制冷',
        '不制冷': '冰箱不制冷',
        '冷量': '冰箱制冷差',
        '温度': '冰箱温控异常',
        '结冰': '冰箱结霜/结冰',
        '耗电': '冰箱耗电量大',

        # --- 洗碗机相关 ---
        '加水': '洗碗机加水故障',
        '漏水': '洗碗机漏水',
        '漏了': '洗碗机漏水',
        '烘干': '洗碗机不烘干',
        '干燥': '洗碗机不烘干',
        '喷水': '洗碗机无法喷水',
        '感应': '洗碗机传感器故障',
        '程序启动不了': '洗碗机程序故障',
        '屏幕': '洗碗机显示故障',
        '门板漏水': '洗碗机漏水',
        '不能喷水': '洗碗机无法喷水',
        '不烘干': '洗碗机不烘干',

        # --- 售后服务相关 ---
        '维修': '售后服务差',
        '售后': '售后服务差',
        '客服': '售后服务差',
        '推诿': '售后服务差',
        '联系不上': '售后服务差',
        '不回复': '售后服务差',
        '400': '售后服务差',
        '电话打不通': '售后服务差',
        '敷衍': '售后服务差',
        '踢皮球': '售后服务差',
        '没人理': '售后服务差',

        # --- 质量与设计缺陷 ---
        '主板': '主板频繁故障',
        '电路板': '主板频繁故障',
        '驱动板': '主板频繁故障',
        '元器件': '主板频繁故障',
        '返修': '返修机当新机卖',
        '翻新': '返修机当新机卖',
        '换标': '品牌混淆欺诈',
        '东芝': '品牌混淆欺诈',
        'COLMO': '品牌混淆欺诈',
        '科幕': '品牌混淆欺诈',

        # --- 使用体验 ---
        '噪音': '产品噪音过大',
        '响': '产品噪音过大',
        '吵': '产品噪音过大',
        '拖拉机': '产品噪音过大',
        '轰鸣': '产品噪音过大',
        '震动': '产品运行不稳定',

        # --- 其他高频有效主题 ---
        '降本': '产品质量下降',
        '品控': '产品质量下降',
        '质量': '产品质量下降',
        '口碑': '品牌形象受损',
        '崩塌': '品牌形象受损',
        '垃圾': '品牌形象受损',
        '劝退': '品牌形象受损',
        '避雷': '品牌形象受损',
        '不行': '产品质量差',
        '太差': '产品质量差',
        '坑': '品牌形象受损',
        '一生黑': '品牌形象受损',

        # --- 智能功能问题 ---
        'wifi': '智能连接故障',
        '频段': '智能连接故障',
        '美居': 'APP控制异常',
        '小美': '语音/APP助手异常',
        '解校验码': '设备认证失败',
        '无法连接': '智能连接故障',
        '连不上': '智能连接故障',
        '不能连接': '智能连接故障',
        '标识不亮': '设备状态异常',
        '打不开': '设备无法启动',

        # --- 特定型号关注 ---
        'BCD': '特定型号质量问题',
        'M1': '洗碗机M1型号故障',
        'K1': '洗碗机K1型号故障',

        # --- 用户情绪与反馈类型 ---
        '无语': '用户不满情绪',
        '受够了': '用户不满情绪',
        '倒霉': '用户不满情绪',
        '郁闷': '用户不满情绪',
        '真服了': '用户不满情绪',
        '不能买': '不推荐购买',
        '不卖': '经销商失去信心',
    }

    # 中文停用词
    stop_words = {
        '的', '了', '和', '是', '就', '都', '而', '及', '与', '或', '其', '在', '上', '下', '这', '那',
        '有', '没有', '不', '太', '很', '非常', '怎么', '为什么', '什么', '哪里', '如何', '我', '你', '他',
        '它', '他们', '我们', '你们', '这个', '那个', '一些', '一点', '一直', '一下', '一切', '真的',
        '感觉', '觉得', '好像', '目前', '已经', '可以', '就是', '不是', '如果', '因为', '所以', '但是'
    }

    try:
        print("🔧 正在连接数据库...")
        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
            SELECT content, sentiment, post_time
            FROM meidi_posts 
            WHERE post_time >= DATE_SUB(NOW(), INTERVAL 1 DAY)
              AND sentiment IN ('负面', 'negative', '中性');
        """
        print("📌 执行 SQL 查询：\n", query.strip())
        cursor.execute(query)
        results = cursor.fetchall()
        conn.close()

        print(f"\n✅ 成功从数据库获取 {len(results)} 条记录\n")

        if len(results) == 0:
            print("⚠️ 当前时间段内无符合条件的数据（可尝试扩大时间范围至 7 天）")
            return

        # 显示前3条原始数据
        print("📋 前3条原始反馈示例：")
        for i, row in enumerate(results[:3]):
            sent = row['sentiment']
            text = row['content'][:80] + "..." if len(row['content']) > 80 else row['content']
            time_str = row['post_time']
            print(f"  [{i+1}] [{sent}] {text} | 时间: {time_str}")
        print()

        # ================= 主题提取函数 =================
        def extract_main_topic(text):
            # --- 过滤明显无关内容 ---
            low_value_patterns = ['哈哈哈', '给度娘', '一楼', '谢谢', '不用谢', '亲', '您好']
            if any(p in text for p in low_value_patterns):
                return "无关回复", "低价值"

            # --- 方法1：jieba关键词匹配 ---
            keywords = jieba.analyse.extract_tags(text, topK=5, withWeight=False)
            keywords = [kw for kw in keywords if len(kw) >= 2 and kw not in stop_words]

            for kw in keywords:
                if kw in keyword_to_topic:
                    return keyword_to_topic[kw], f"关键词:{kw}"

            # --- 方法2：全文模糊匹配关键词 ---
            for key_word, mapped_topic in keyword_to_topic.items():
                if key_word in text:
                    return mapped_topic, f"全文匹配:{key_word}"

            # --- 方法3：正则模式识别 ---
            patterns = [
                (r'(买|用)[了]?[半\d]+[天日月年]', '产品寿命短'),          # “用了三个月”
                (r'(才|刚)(买|用).*坏', '产品寿命短'),                   # “刚买就坏”
                (r'(修了|维修|返修).*次', '维修频繁'),                  # “修了两次”
                (r'过了.*保|保修期[过后]', '保修期后故障'),
                (r'(噪音|响得|吵死|像拖拉机|轰鸣)', '产品噪音过大'),
                (r'(遇到|也碰到|同款|一样问题|我也遇到了)', '问题复现高发'),  # 强信号！
                (r'(联系不上|没人理|推诿|踢皮球|敷衍)', '售后服务差'),
            ]
            for pattern, topic in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    return topic, f"正则匹配:{pattern[:10]}..."

            return "其他问题", "无匹配"

        # ================ 开始处理每条数据 ================
        print("🧠 正在进行主题分类与聚合...\n")
        topic_counter = defaultdict(int)
        topic_to_samples = defaultdict(list)
        topic_to_trigger = defaultdict(list)

        for i, row in enumerate(results):
            text = str(row['content']).strip() if row['content'] else ''
            if not text:
                continue

            print(f"[文本{i+1}] 原文: {text}")
            topic, trigger = extract_main_topic(text)
            if topic != "无关回复":  # 可选择是否统计“低价值”回复
                topic_counter[topic] += 1
                topic_to_samples[topic].append(text)
                topic_to_trigger[topic].append(trigger)
            print(f"     → 归入主题: '{topic}' (触发词: {trigger})\n")

        # ================ 输出最终结果 ================
        print("=" * 60)
        print("🏆 最终热点主题排名（Top 5）:")
        sorted_topics = sorted(topic_counter.items(), key=lambda x: -x[1])[:5]

        if not sorted_topics:
            print("❌ 未生成任何有效主题，请检查关键词映射规则")
            return

        for topic, count in sorted_topics:
            sample = topic_to_samples[topic][0][:60] + "..."
            triggers = list(set(topic_to_trigger[topic]))[:3]
            print(f"  🔥 {topic}: 出现 {count} 次 | 触发词: {triggers} | 示例: “{sample}”")

        print("\n💡 提示：主题分类已完成。若‘其他问题’仍较多，建议补充关键词或调整正则。")

    except Exception as e:
        print("❌ 发生异常:", str(e))
        print("\n详细错误：")
        traceback.print_exc()


# ========== 运行入口 ==========
if __name__ == '__main__':
    main()
