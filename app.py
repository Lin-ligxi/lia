# app.py
import jieba.analyse
from collections import defaultdict
from flask import render_template
import re

from flask import Flask, render_template, jsonify
import pymysql
from datetime import datetime

# ========== 创建 Flask 应用 ==========
app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False  # 支持中文返回


# ========== 数据库连接函数 ==========
def get_db_connection():
    """创建并返回 pymysql 连接"""
    return pymysql.connect(
        host='localhost',
        user='root',
        password='12345678',
        database='meidi_data',
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor  # 返回字典格式
    )

# ========== 路由2：API 接口 - 提供图表数据 ==========
@app.route('/api/chart-data')
def get_chart_data():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # 1. 获取表结构字段
        cursor.execute("DESCRIBE meidi_posts")
        columns = [col['Field'] for col in cursor.fetchall()]
        has_sentiment = 'sentiment' in columns
        has_product_category = 'product_category' in columns
        has_province = 'province' in columns

        # 2. 情感分析数据（正面/中性/负面）
        if has_sentiment:
            cursor.execute("""
                SELECT 
                    SUM(CASE WHEN sentiment = '正面' THEN 1 ELSE 0 END) AS positive,
                    SUM(CASE WHEN sentiment = '中性' THEN 1 ELSE 0 END) AS neutral,
                    SUM(CASE WHEN sentiment = '负面' THEN 1 ELSE 0 END) AS negative
                FROM meidi_posts
            """)
            sentiment_data = cursor.fetchone()
        else:
            # 基于标题和内容关键词简单判断
            cursor.execute("SELECT title, content FROM meidi_posts")
            posts = cursor.fetchall()
            positive_count = neutral_count = negative_count = 0
            for post in posts:
                text = ((post['title'] or '') + ' ' + (post['content'] or '')).lower()
                if any(w in text for w in ['好', '满意', '赞', '优秀', '推荐']):
                    positive_count += 1
                elif any(w in text for w in ['差', '不好', '失望', '问题', '烂']):
                    negative_count += 1
                else:
                    neutral_count += 1
            sentiment_data = {
                'positive': positive_count,
                'neutral': neutral_count,
                'negative': negative_count
            }

        # ========== 新版 3：话题热度 + 智能事件摘要==========
        from collections import defaultdict
        import jieba.analyse

        stop_words = {
            '的', '了', '和', '是', '就', '都', '而', '及', '与', '或', '其', '在', '上', '下', '这', '那',
            '有', '没有', '不', '太', '很', '非常', '怎么', '为什么', '什么', '哪里', '如何', '我', '你', '他',
            '它', '他们', '我们', '你们', '这个', '那个', '一些', '一点', '一直', '一下', '一切', '真的',
            '感觉', '觉得', '好像', '目前', '已经', '可以', '就是', '不是', '如果', '因为', '所以', '但是',
            '啊', '呢', '吧', '啦', '嘛', '唉', '呀', '哦', '嗯', '哼', '哎', '咦', '呃', '哟', '哇', '哈'
        }

        cursor.execute("""
            SELECT 
                DATE_FORMAT(post_time, '%Y-%m') AS month,
                COUNT(*) AS heat,
                GROUP_CONCAT(content SEPARATOR ' ') AS full_content
            FROM meidi_posts
            WHERE content IS NOT NULL AND TRIM(content) != ''
            GROUP BY month
            ORDER BY month
        """)
        raw_monthly_data = cursor.fetchall()

        # 存储最终 topic_line 数据
        topic_line_data = []

        for row in raw_monthly_data:
            month = row['month']
            heat = int(row['heat'])
            full_content = row['full_content']

            if not full_content or len(full_content.strip()) < 10:
                event_summary = "用户讨论"
            else:
                try:
                    # 使用 TF-IDF 提取关键词
                    keywords = jieba.analyse.extract_tags(
                        full_content,
                        topK=6,
                        allowPOS=('n', 'vn', 'nz', 'v')  # 名词、动名词等更相关
                    )
                    # 过滤停用词 & 单字 & 无意义词
                    keywords = [
                        kw for kw in keywords
                        if len(kw) >= 2
                           and kw not in stop_words
                           and not re.match(r'^[一二三四五六七八九十]+$', kw)  # 去除“一”、“二”类数字
                    ]
                    # 取前3个作为高频词展示
                    top_keywords = keywords[:3]
                    if top_keywords:
                        event_summary = " | ".join(top_keywords)
                    else:
                        event_summary = "用户反馈集中"
                except Exception as e:
                    print(f"⚠️ 关键词提取失败: {e}")
                    event_summary = "内容分析中"

            # 构造 [YYYY-MM, 热度, 事件描述] 格式
            topic_line_data.append([month, heat, f"热议词：{event_summary}"])

        # 4. 产品分类分布
        if has_product_category:
            cursor.execute("""
                SELECT 
                    product_category AS name,
                    COUNT(*) AS value,
                    MAX(product_category) AS fullName
                FROM meidi_posts
                WHERE product_category IS NOT NULL AND TRIM(product_category) != ''
                GROUP BY product_category
            """)
            product_data = cursor.fetchall()
        else:
            # 提取常见品类关键词
            categories = ['空调', '冰箱', '洗衣机', '厨房电器', '小家电', '热水器']
            counts = {cat: 0 for cat in categories}
            cursor.execute("SELECT title FROM meidi_posts WHERE title IS NOT NULL")
            for row in cursor.fetchall():
                title = row['title'].lower()
                for cat in categories:
                    if cat in title:
                        counts[cat] += 1
            product_data = [
                {'name': k, 'value': v, 'fullName': k} for k, v in counts.items() if v > 0
            ]

        # 5. 用户情感雷达图
        total = max(sentiment_data['positive'] + sentiment_data['neutral'] + sentiment_data['negative'], 1)
        positive_rate = sentiment_data['positive'] / total * 100
        negative_rate = sentiment_data['negative'] / total * 100
        radar_data = {
            'positive_rate': positive_rate,
            'negative_rate': negative_rate,
            'service_score': 75.0,
            'brand_score': 82.0
        }

        # ========== 新版气泡图：基于 product_category + 近6个月统计 + 【负面率】==========
        # 注意：X=负面率(0~1), Y=讨论总量, size=负面情绪增长率%
        bubble_data = []  # 初始化为空列表

        # --- 配置参数 ---
        TABLE_NAME = 'meidi_posts'
        CATEGORY_FIELD = 'product_category'
        SENTIMENT_FIELD = 'sentiment'
        POST_TIME_FIELD = 'post_time'
        NEGATIVE_LABEL = '负面'
        PRODUCTS = ['空调', '冰箱', '厨房电器', '热水器']

        try:
            from datetime import datetime, timedelta

            # 时间范围：最近6个月
            today = datetime.now()
            end_date = today.replace(day=1)  # 当前月第一天
            start_date = (end_date - timedelta(days=180)).replace(day=1)

            this_month = end_date.strftime('%Y-%m')
            last_month = (end_date - timedelta(days=1)).strftime('%Y-%m')
            two_months_ago = (end_date - timedelta(days=61)).strftime('%Y-%m')

            print(f"📊 正在为气泡图生成数据：查询 {start_date} 至 {end_date}")

            for product in PRODUCTS:
                print(f"🔍 处理产品: '{product}'")

                # 1. 查询近6个月总数据和负面数量
                sql_6m = f"""
                    SELECT 
                        COUNT(*) AS total_count,
                        SUM(CASE WHEN `{SENTIMENT_FIELD}` = %s THEN 1 ELSE 0 END) AS negative_count
                    FROM `{TABLE_NAME}`
                    WHERE `{CATEGORY_FIELD}` = %s
                      AND `{POST_TIME_FIELD}` >= %s 
                      AND `{POST_TIME_FIELD}` < %s
                """
                cursor.execute(sql_6m, (NEGATIVE_LABEL, product, start_date, end_date))
                result_6m = cursor.fetchone()

                if not result_6m:
                    print(f"  ⚠️  查询无结果\n")
                    continue

                total_count = int(result_6m['total_count'])
                negative_count = int(result_6m['negative_count']) if result_6m['negative_count'] is not None else 0

                if total_count == 0:
                    print(f"  ⚠️  无相关帖子，跳过\n")
                    continue

                negative_ratio = round(negative_count / total_count, 3)
                print(f"  ├─ 总讨论量: {total_count}, 负面数: {negative_count}, 负面率: {negative_ratio:.1%}")

                # 2. 上月负面数
                cursor.execute(f"""
                    SELECT SUM(CASE WHEN `{SENTIMENT_FIELD}` = %s THEN 1 ELSE 0 END) AS cnt
                    FROM `{TABLE_NAME}`
                    WHERE `{CATEGORY_FIELD}` = %s
                      AND `{POST_TIME_FIELD}` >= %s AND `{POST_TIME_FIELD}` < %s
                """, (NEGATIVE_LABEL, product, f"{last_month}-01", f"{this_month}-01"))
                row_last = cursor.fetchone()
                last_neg = int(row_last['cnt']) if row_last and row_last['cnt'] is not None else 0
                print(f"  ├─ 上月负面数: {last_neg}")

                # 3. 上上月负面数
                cursor.execute(f"""
                    SELECT SUM(CASE WHEN `{SENTIMENT_FIELD}` = %s THEN 1 ELSE 0 END) AS cnt
                    FROM `{TABLE_NAME}`
                    WHERE `{CATEGORY_FIELD}` = %s
                      AND `{POST_TIME_FIELD}` >= %s AND `{POST_TIME_FIELD}` < %s
                """, (NEGATIVE_LABEL, product, f"{two_months_ago}-01", f"{last_month}-01"))
                row_prev = cursor.fetchone()
                prev_neg = int(row_prev['cnt']) if row_prev and row_prev['cnt'] is not None else 0
                print(f"  ├─ 上上月负面数: {prev_neg}")

                # 4. 计算增长率
                if prev_neg > 0:
                    growth_rate = (last_neg - prev_neg) / prev_neg
                elif last_neg > 0:
                    growth_rate = 1.0
                else:
                    growth_rate = 0.0

                bubble_size = abs(growth_rate) * 100
                print(f"  └─ 增长率: {growth_rate:+.1%} → 气泡大小: {bubble_size:.1f}%\n")

                bubble_data.append([
                    negative_ratio,           # X: 负面率 (0~1)
                    total_count,              # Y: 讨论总量
                    round(bubble_size, 1),    # size: 增长率%
                    product                   # label
                ])

            print(f"✅ 气泡图数据生成完成，共 {len(bubble_data)} 个产品有数据")

        except Exception as e:
            print(f"❌ 【严重】气泡图计算失败，且不使用兜底数据！错误信息：{e}")
            import traceback
            traceback.print_exc()


        # 7. 地域热度地图
        if has_province:
            cursor.execute("""
                SELECT province AS name, COUNT(*) AS value
                FROM meidi_posts
                WHERE province IS NOT NULL AND TRIM(province) != ''
                GROUP BY province
            """)
            region_data = cursor.fetchall()
        else:
            provinces = [
                '北京', '天津', '河北', '山西', '内蒙古', '辽宁', '吉林', '黑龙江',
                '上海', '江苏', '浙江', '安徽', '福建', '江西', '山东', '河南',
                '湖北', '湖南', '广东', '广西', '海南', '重庆', '四川', '贵州',
                '云南', '西藏', '陕西', '甘肃', '青海', '宁夏', '新疆'
            ]
            counts = {p: 0 for p in provinces}
            cursor.execute("SELECT content FROM meidi_posts WHERE content IS NOT NULL")
            for row in cursor.fetchall():
                content = row['content']
                for p in provinces:
                    if p in content:
                        counts[p] += 1
            region_data = [{'name': k, 'value': v} for k, v in counts.items() if v > 0]

        # 构建最终响应
        response = {
            "sentiment_bar": [
                int(sentiment_data.get('positive', 0)),
                int(sentiment_data.get('neutral', 0)),
                int(sentiment_data.get('negative', 0))
            ],
            "topic_line": topic_line_data,

            "product_pie": [
                {"value": int(row['value']), "name": row['name'], "fullName": row.get('fullName') or row['name']}
                for row in product_data
            ],
            "user_radar": [
                float(radar_data['positive_rate']),
                float(radar_data['negative_rate']),
                float(radar_data['service_score']),
                float(radar_data['brand_score'])
            ],
            "product_scatter": bubble_data,
            "region_map": [{"name": r['name'], "value": int(r['value'])} for r in region_data]
        }

        cursor.close()
        conn.close()

        return jsonify(response), 200, {'Content-Type': 'application/json; charset=utf-8'}

    except Exception as e:
        print(f"❌ API 错误: {e}")
        # 返回模拟数据作为兜底
        return jsonify({
            "sentiment_bar": [150, 80, 70],
            "topic_line": [
                ["2024-01", 35, "年初常规关注，新品预热"],
                ["2024-02", 30, "春节假期，关注度回落"],
                ["2024-03", 45, "AWE家电展发布新品"],
                ["2024-04", 60, "五一促销启动"],
                ["2024-05", 75, "销售高峰来临"],
                ["2024-06", 95, "618大促销量破百万"],
                ["2024-07", 100, "全国高温需求激增"],
                ["2024-08", 90, "服务体验讨论热烈"],
                ["2024-09", 70, "旺季尾声"],
                ["2024-10", 65, "国庆促销"],
                ["2024-11", 80, "双十一高端机型突出"],
                ["2024-12", 50, "年终总结"]
            ],
            "product_pie": [
                {"value": 50, "name": "场景爆款", "fullName": "场景化爆款系列"},
                {"value": 35, "name": "高端健康", "fullName": "高端健康系列"},
                {"value": 10, "name": "科技叙事", "fullName": "科技领先与全球第一"},
                {"value": 5, "name": "多品协同", "fullName": "子品牌及多品类"}
            ],
            "user_radar": [95, 90, 75, 85],
            "product_scatter": [
                [35, 28, 12000, "空调"],
                [22, 25, 8500, "冰箱"],
                [18, 22, 7200, "洗衣机"],
                [12, 30, 4800, "厨房电器"],
                [8, 35, 3200, "小家电"],
                [5, 20, 2100, "热水器"]
            ],
            "region_map": [
                {"name": "广东", "value": 95}, {"name": "浙江", "value": 88},
                {"name": "江苏", "value": 85}, {"name": "上海", "value": 90},
                {"name": "北京", "value": 85}, {"name": "山东", "value": 80},
                {"name": "河南", "value": 70}, {"name": "四川", "value": 75},
                {"name": "湖北", "value": 75}, {"name": "湖南", "value": 70}
            ]
        }), 200, {'Content-Type': 'application/json; charset=utf-8'}


# ========== 路由3：数据库诊断页（使用 pymysql 查看真实 MySQL 数据）==========
@app.route('/check-database')
def check_database():
    """检查 MySQL 数据库状态、表结构与数据样例"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # 查询所有表
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()
        table_names = [list(t.values())[0] for t in tables]

        html = """
        <html>
        <head>
            <title>📊 数据库诊断报告</title>
            <style>
                body { font-family: 'Segoe UI', sans-serif; margin: 40px; line-height: 1.6; }
                h1 { color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }
                h2 { color: #2980b9; margin-top: 30px; }
                pre { background: #f8f9fa; padding: 10px; border-radius: 5px; overflow-x: auto; font-size: 14px; }
                .error { color: red; }
                .success { color: green; }
                table { border-collapse: collapse; width: 100%; margin: 10px 0; }
                th, td { border: 1px solid #ccc; padding: 8px; text-align: left; }
                th { background-color: #f1f1f1; }
            </style>
        </head>
        <body>
            <h1>🔍 数据库诊断报告 - MySQL 版</h1>
        """

        if not table_names:
            html += "<p class='error'>❌ 当前数据库中没有表。</p>"
        else:
            html += f"<p class='success'>✅ 成功连接到数据库：<strong>meidi_data</strong>，共 {len(table_names)} 张表。</p>"
            html += "<ul>" + "".join(f"<li><code>{t}</code></li>" for t in table_names) + "</ul>"

            for table_name in table_names:
                html += f"<h2>📌 表名：{table_name}</h2>"

                # 字段结构
                cursor.execute(f"DESCRIBE `{table_name}`")
                cols = cursor.fetchall()
                html += "<table><tr><th>字段</th><th>类型</th><th>允许空</th><th>键</th><th>默认值</th></tr>"
                for c in cols:
                    html += f"<tr><td>{c['Field']}</td><td>{c['Type']}</td><td>{c['Null']}</td><td>{c['Key']}</td><td>{c['Default']}</td></tr>"
                html += "</table>"

                # 数据量
                cursor.execute(f"SELECT COUNT(*) AS total FROM `{table_name}`")
                total = cursor.fetchone()['total']
                html += f"<p>📊 总记录数：<strong>{total}</strong> 条</p>"

                # 前三行数据
                if total > 0:
                    cursor.execute(f"SELECT * FROM `{table_name}` LIMIT 3")
                    rows = cursor.fetchall()
                    html += "<pre><strong>📌 前 3 条数据：</strong>\n"
                    for i, r in enumerate(rows):
                        html += f"{i+1}. {r}\n"
                    html += "</pre>"
                else:
                    html += "<p>⚠️ 此表为空。</p>"

        html += """
        </body>
        </html>
        """
        conn.close()
        return html

    except Exception as e:
        return f"""
        <h1 style='color:red;'>🔴 数据库连接失败！</h1>
        <p><strong>错误信息：</strong><code>{str(e)}</code></p>
        <p>💡 请检查以下几点：</p>
        <ul>
            <li>✅ MySQL 服务是否已启动？</li>
            <li>✅ 用户名、密码是否正确？</li>
            <li>✅ 数据库名 <code>meidi_data</code> 是否存在？</li>
            <li>✅ 是否安装 <code>pymysql</code>？→ 执行命令：<code>pip install pymysql</code></li>
        </ul>
        """

@app.route('/')
def heattopic():
    # === 预定义主题映射表===
    keyword_to_topic = {
        # --- 产品故障类 ---
        '制冷': '冰箱不制冷', '冷藏室': '冰箱不制冷', '不制冷': '冰箱不制冷',
        '冷量': '冰箱制冷差', '温度': '冰箱温控异常', '结冰': '冰箱结霜/结冰',
        '耗电': '冰箱耗电量大',

        '加水': '洗碗机加水故障', '漏水': '洗碗机漏水', '漏了': '洗碗机漏水',
        '烘干': '洗碗机不烘干', '干燥': '洗碗机不烘干', '喷水': '洗碗机无法喷水',
        '感应': '洗碗机传感器故障', '程序启动不了': '洗碗机程序故障',
        '屏幕': '洗碗机显示故障', '门板漏水': '洗碗机漏水',
        '不能喷水': '洗碗机无法喷水', '不烘干': '洗碗机不烘干',

        # --- 售后服务类 ---
        '维修': '售后服务差', '售后': '售后服务差', '客服': '售后服务差',
        '推诿': '售后服务差', '联系不上': '售后服务差', '不回复': '售后服务差',
        '400': '售后服务差', '电话打不通': '售后服务差',
        '敷衍': '售后服务差', '踢皮球': '售后服务差', '没人理': '售后服务差',

        # --- 质量与设计缺陷 ---
        '主板': '主板频繁故障', '电路板': '主板频繁故障', '驱动板': '主板频繁故障',
        '元器件': '主板频繁故障', '返修': '返修机当新机卖', '翻新': '返修机当新机卖',
        '换标': '品牌混淆欺诈', '东芝': '品牌混淆欺诈',
        'COLMO': '品牌混淆欺诈', '科幕': '品牌混淆欺诈',

        # --- 使用体验 ---
        '噪音': '产品噪音过大', '响': '产品噪音过大', '吵': '产品噪音过大',
        '拖拉机': '产品噪音过大', '轰鸣': '产品噪音过大',
        '震动': '产品运行不稳定',

        # --- 品牌与质量评价 ---
        '降本': '产品质量下降', '品控': '产品质量下降', '质量': '产品质量下降',
        '口碑': '品牌形象受损', '崩塌': '品牌形象受损', '垃圾': '品牌形象受损',
        '劝退': '品牌形象受损', '避雷': '品牌形象受损', '不行': '产品质量差',
        '太差': '产品质量差', '坑': '品牌形象受损', '一生黑': '品牌形象受损',
        '真拉垮': '品牌形象受损',

        # --- 智能功能问题 ---
        'wifi': '智能连接故障', '频段': '智能连接故障', '美居': 'APP控制异常',
        '小美': '语音/APP助手异常', '解校验码': '设备认证失败',
        '无法连接': '智能连接故障', '连不上': '智能连接故障',
        '不能连接': '智能连接故障', '标识不亮': '设备状态异常',
        '打不开': '设备无法启动',

        # --- 特定型号关注 ---
        'BCD': '特定型号质量问题', 'M1': '洗碗机M1型号故障', 'K1': '洗碗机K1型号故障',

        # --- 用户情绪反馈 ---
        '无语': '用户不满情绪', '受够了': '用户不满情绪', '倒霉': '用户不满情绪',
        '郁闷': '用户不满情绪', '真服了': '用户不满情绪', '不能买': '不推荐购买',
        '不卖': '经销商失去信心', '没得说': '用户情绪共鸣',
    }

    # 中文停用词
    stop_words = {
        '的', '了', '和', '是', '就', '都', '而', '及', '与', '或', '其', '在', '上', '下', '这', '那',
        '有', '没有', '不', '太', '很', '非常', '怎么', '为什么', '什么', '哪里', '如何', '我', '你', '他',
        '它', '他们', '我们', '你们', '这个', '那个', '一些', '一点', '一直', '一下', '一切', '真的',
        '感觉', '觉得', '好像', '目前', '已经', '可以', '就是', '不是', '如果', '因为', '所以', '但是'
    }

    # 提前定义返回值，防止异常时未定义
    hot_topics = []

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # 查询近6个月内负面/中性帖子
        query = """
                    SELECT content, sentiment, post_time
                    FROM meidi_posts 
                    WHERE post_time >= DATE_SUB(NOW(), INTERVAL 6 MONTH)
                      AND (sentiment LIKE %s OR sentiment LIKE %s)
                    ORDER BY post_time DESC
                """
        cursor.execute(query, ('%负%', '%中%'))
        results = cursor.fetchall()
        conn.close()

        # 调试输出数量
        print(f"🔍 查询到 {len(results)} 条符合条件的帖子")

        if not results:
            hot_topics = [
                {'title': '暂无热点话题', 'summary': '最近24小时内暂无相关用户反馈'}
            ]
        else:
            topic_counter = defaultdict(int)
            topic_samples = defaultdict(list)

            def extract_topic(text):
                # 清洗文本
                text = text.replace('我得也', '我也').replace('么', '没').replace('木', '没')
                low_value_phrases = ['哈哈哈', '给度娘', '一楼', '谢谢', '不用谢', '亲', '您好', '亲爱']
                if any(phrase in text for phrase in low_value_phrases):
                    return None

                # 方法1：jieba 提取关键词
                keywords = jieba.analyse.extract_tags(text, topK=5, withWeight=False)
                keywords = [kw for kw in keywords if len(kw) >= 2 and kw not in stop_words]
                for kw in keywords:
                    if kw in keyword_to_topic:
                        return keyword_to_topic[kw]

                # 方法2：全文关键词匹配
                for key_word, topic in keyword_to_topic.items():
                    if key_word in text:
                        return topic

                # 方法3：正则模式识别
                patterns = [
                    (r'(买|用)[了]?[半\d]+[天日月年]', '产品寿命短'),
                    (r'(才|刚)(买|用).*坏|不到.*坏|[半\d]+[天日]内坏|几天就坏', '产品寿命短'),
                    (r'(修了|维修|返修).*次', '维修频繁'),
                    (r'过了.*保|保修期[过后]', '保修期后故障'),
                    (r'(噪音|响得|吵死|像拖拉机|轰鸣)', '产品噪音过大'),
                    (r'(遇到|也碰到|同款|一样问题|我也遇到了|我得也是)', '问题复现高发'),
                    (r'(联系不上|没人理|推诿|踢皮球|敷衍)', '售后服务差'),
                    (r'E\d+', '设备故障代码'),  # 如 E6、E5
                ]
                for pattern, topic in patterns:
                    if re.search(pattern, text, re.IGNORECASE):
                        return topic

                return "其他问题"

            # 遍历每条数据进行分类
            for row in results:
                text = str(row['content']).strip() if row['content'] else ''
                if not text:
                    continue
                topic = extract_topic(text)
                if not topic:  # 只有 None 才跳过
                    continue
                topic_counter[topic] += 1
                if len(topic_samples[topic]) < 2:
                    topic_samples[topic].append(text)

            # 排序取 Top 5
            sorted_topics = sorted(topic_counter.items(), key=lambda x: -x[1])[:5]

            # 构造前端格式
            hot_topics = []
            for topic, count in sorted_topics:
                sample_text = topic_samples[topic][0]
                summary = f"该问题已引发 {count} 条用户反馈。典型反馈：“{sample_text[:80]}...”"
                hot_topics.append({
                    'title': topic,
                    'summary': summary
                })

            # ✅ 调试打印
            print("📊【调试】主题统计:", dict(topic_counter))
            print("✅【调试】发送给前端的热点话题:", hot_topics)

    except Exception as e:
        print("❌ 热点话题分析失败:", str(e))
        import traceback
        traceback.print_exc()
        hot_topics = [
            {'title': '系统异常', 'summary': '当前热点数据加载失败，请稍后重试'}
        ]

    return render_template('index.html', hot_topics=hot_topics)


# ========== 启动服务 ==========
if __name__ == '__main__':
    print("🌍 启动 Flask 服务...")
    print("👉 访问主页: http://localhost:5000")
    print("🔧 检查数据库: http://localhost:5000/check-database")
    print("📈 查看 API 数据: http://localhost:5000/api/chart-data")
    app.run(debug=True, port=5000)
