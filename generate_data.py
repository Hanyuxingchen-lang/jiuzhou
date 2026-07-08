import random
import datetime
import pandas as pd # pyright: ignore[reportMissingModuleSource]

# 基础枚举数据
provinces = ["广东省","江苏省","浙江省","山东省","四川省","湖北省","湖南省","北京市","上海市","福建省","河南省","河北省","陕西省","重庆市","辽宁省","安徽省","广西省","云南省","江西省"]
cities = {
    "广东省":["深圳市","广州市","佛山市","东莞市"],
    "江苏省":["南京市","苏州市","无锡市"],
    "浙江省":["杭州市","宁波市"],
    "山东省":["青岛市","济南市"],
    "四川省":["成都市"],
    "湖北省":["武汉市"],
    "湖南省":["长沙市"],
    "北京市":["北京市"],
    "上海市":["上海市"],
    "福建省":["厦门市","福州市"],
    "河南省":["郑州市"],
    "河北省":["石家庄市"],
    "陕西省":["西安市"],
    "重庆市":["重庆市"],
    "辽宁省":["大连市","沈阳市"],
    "安徽省":["合肥市"],
    "广西省":["南宁市"],
    "云南省":["昆明市"],
    "江西省":["南昌市"]
}
levels = [1,2,3,4,5]
genders = ["男","女"]
devices = ["Android","iOS","Windows小程序"]
channels = ["短视频广告","搜索引流","社群分享","线下门店","直播带货"]
categories = ["数码","服饰","家电","食品","美妆"]
pay_status = ["已支付","退款","待支付"]
pay_channels = ["微信支付","支付宝","银行卡"]
behaviors = ["浏览","加购","收藏","下单","评价","退店"]

# 生成日期区间 2024-01-01 ~ 2024-12-31
def random_date():
    start = datetime.date(2024,1,1)
    end = datetime.date(2024,12,31)
    delta = end - start
    rand_day = random.randint(0, delta.days)
    return start + datetime.timedelta(days=rand_day)

# 1. 生成用户表10万条
user_list = []
for i in range(100000):
    uid = f"U{i+1:06d}"
    dt = random_date()
    p = random.choice(provinces)
    c = random.choice(cities[p])
    lv = random.choice(levels)
    g = random.choice(genders)
    age = random.randint(18,50)
    dev = random.choice(devices)
    ch = random.choice(channels)
    user_list.append([uid, dt, p, c, lv, g, age, dev, ch])
df_user = pd.DataFrame(user_list, columns=["user_id","register_date","province","city","user_level","gender","age","device_type","source_channel"])
df_user.to_csv("./data/user_info.csv", index=False, encoding="utf-8-sig")

# 2. 订单表15万条
order_list = []
user_ids = df_user["user_id"].tolist()
for i in range(150000):
    oid = f"OD{i+1:06d}"
    uid = random.choice(user_ids)
    dt = random_date()
    p = random.choice(provinces)
    c = random.choice(cities[p])
    amount = round(random.uniform(0.1,9999),2)
    cate = random.choice(categories)
    pay_st = random.choice(pay_status)
    pay_ch = random.choice(pay_channels)
    order_list.append([oid,uid,dt,p,c,amount,cate,pay_st,pay_ch])
df_order = pd.DataFrame(order_list, columns=["order_id","user_id","order_date","province","city","pay_amount","product_category","pay_status","pay_channel"])
df_order.to_csv("./data/order_data.csv", index=False, encoding="utf-8-sig")

# 3. 行为日志20万条
behavior_list = []
for i in range(200000):
    bid = f"BH{i+1:06d}"
    uid = random.choice(user_ids)
    dt = random_date()
    p = random.choice(provinces)
    c = random.choice(cities[p])
    bt = random.choice(behaviors)
    minute = random.randint(0,120)
    behavior_list.append([bid,uid,dt,p,c,bt,minute])
df_behavior = pd.DataFrame(behavior_list, columns=["behavior_id","user_id","visit_date","province","city","behavior_type","stay_minute"])
df_behavior.to_csv("./data/user_behavior.csv", index=False, encoding="utf-8-sig")
print("海量CSV数据生成完成，存放至./data文件夹")