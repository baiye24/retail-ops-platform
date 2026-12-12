"""确定性只读经营工具，不执行模型生成的 SQL。"""
from datetime import date, datetime, time, timedelta
from sqlalchemy import text
from app.api.hq_common import CHINA_TZ, check_store_filter
from app.api.orders import fail

RULES = {"price_step_percent": 5, "max_change_percent": 10,
         "minimum_margin_percent": 20, "cooldown_hours": 24,
         "minimum_sales_units": 5, "growth_percent": 20,
         "tight_cover_days": 3, "high_cover_days": 14, "target_cover_days": 7}


def scope(db, date_from, date_to, store_id):
    today = datetime.now(CHINA_TZ).date()
    days = (date_to - date_from).days + 1
    if not 1 <= days <= 30 or date_to >= today:
        fail("INVALID_DATE_RANGE", "请选择截至昨天的1至30个完整北京时间业务日", 422)
    check_store_filter(db, store_id)
    return {"date_from": date_from.isoformat(), "date_to": date_to.isoformat(),
            "store_id": store_id, "days": days, "timezone": "Asia/Shanghai"}


def params(s):
    start = date.fromisoformat(s['date_from']); end = date.fromisoformat(s['date_to']) + timedelta(days=1)
    return {"start": datetime.combine(start, time.min, CHINA_TZ),
            "end": datetime.combine(end, time.min, CHINA_TZ),
            "prev": datetime.combine(start - timedelta(days=s['days']), time.min, CHINA_TZ),
            "store": s['store_id']}


METRICS_SQL = """
WITH paid AS (
 SELECT id, store_id, paid_at FROM orders
 WHERE status IN ('PAID','COMPLETED') AND paid_at >= :prev AND paid_at < :end
 AND (CAST(:store AS bigint) IS NULL OR store_id = :store)
), units AS (
 SELECT o.store_id, i.product_id,
 COALESCE(SUM(i.quantity) FILTER (WHERE o.paid_at >= :start),0) AS sold_qty,
 COALESCE(SUM(i.quantity) FILTER (WHERE o.paid_at < :start),0) AS previous_qty,
 COALESCE(SUM(i.line_total_cents) FILTER (WHERE o.paid_at >= :start),0) AS gross_cents
 FROM paid o JOIN order_items i ON i.order_id=o.id AND i.item_type='PRODUCT'
 GROUP BY o.store_id,i.product_id
), consumption AS (
 SELECT o.store_id,c.product_id,SUM(c.quantity) AS consumed_qty
 FROM paid o JOIN order_items i ON i.order_id=o.id
 JOIN order_item_components c ON c.order_item_id=i.id
 WHERE o.paid_at >= :start GROUP BY o.store_id,c.product_id
)
SELECT sp.store_id,s.name AS store_name,sp.product_id,p.name AS product_name,p.sku,
 sp.price_cents,sp.price_version,sp.estimated_cost_cents,sp.min_price_cents,sp.max_price_cents,
 sp.last_price_changed_at, now() AS observed_at, inv.available_qty,
 COALESCE(u.sold_qty,0) AS sold_qty,COALESCE(u.previous_qty,0) AS previous_qty,
 COALESCE(u.gross_cents,0) AS gross_cents,COALESCE(c.consumed_qty,0) AS consumed_qty
 FROM store_products sp JOIN stores s ON s.id=sp.store_id
 JOIN products p ON p.id=sp.product_id
 JOIN inventory inv ON inv.store_id=sp.store_id AND inv.product_id=sp.product_id
 LEFT JOIN units u ON u.store_id=sp.store_id AND u.product_id=sp.product_id
 LEFT JOIN consumption c ON c.store_id=sp.store_id AND c.product_id=sp.product_id
 WHERE s.status='OPEN' AND p.status='ACTIVE' AND sp.is_active
 AND (CAST(:store AS bigint) IS NULL OR sp.store_id=:store)
 AND (CAST(:product AS bigint) IS NULL OR sp.product_id=:product)
 ORDER BY sp.store_id,sp.product_id
"""


def price_allowed(r, new):
    old, cost = r['price_cents'], r['estimated_cost_cents']
    return (old > 0 and new > 0 and new != old and cost is not None
            and abs(new-old)*100 <= old*RULES["max_change_percent"] and (new-cost)*100 >= new*RULES["minimum_margin_percent"]
            and r['min_price_cents'] <= new <= r['max_price_cents']
            and (r['last_price_changed_at'] is None or
                 r['observed_at']-r['last_price_changed_at'] >= timedelta(hours=RULES["cooldown_hours"])))


def metrics(db, s, product_id=None):
    result = []
    for row in db.execute(text(METRICS_SQL), {**params(s), 'product': product_id}).mappings():
        r = dict(row)
        # PostgreSQL 的 SUM(bigint) 返回 Decimal，统一保留整数分及整数件。
        for k in ('sold_qty','previous_qty','gross_cents','consumed_qty'):
            r[k] = int(r[k])
        q, prev, used, stock, days = (r['sold_qty'],r['previous_qty'],r['consumed_qty'],r['available_qty'],s['days'])
        cover = stock*days/used if used else None
        r['cover_days'] = round(cover,2) if cover is not None else None
        r['growth_percent'] = round((q-prev)*100/prev,2) if prev else None
        r['replenish_qty'] = max(0, (used*RULES["target_cover_days"]+days-1)//days-stock)
        r['direction'] = None; r['suggested_price_cents'] = None; r['reason'] = ''
        old = r['price_cents']; new = old
        if q >= RULES["minimum_sales_units"] and prev > 0 and q*100 >= prev*(100+RULES["growth_percent"]) and used > 0 and stock*days <= RULES["tight_cover_days"]*used:
            new = (old*(100+RULES["price_step_percent"])+50)//100
            direction, reason = 'PRICE_INCREASE',f'单品销量较上期增长至少{RULES["growth_percent"]}%，当前库存覆盖不超过{RULES["tight_cover_days"]}天'
        elif prev >= RULES["minimum_sales_units"] and q*100 <= prev*(100-RULES["growth_percent"]) and stock > 0 and (used == 0 or stock*days >= RULES["high_cover_days"]*used):
            new = (old*(100-RULES["price_step_percent"])+50)//100
            direction, reason = 'DISCOUNT_PRICE',f'单品销量较上期下降至少{RULES["growth_percent"]}%，库存覆盖至少{RULES["high_cover_days"]}天或期间无消耗'
        else:
            direction, reason = None, '未达到销量与库存联合筛选条件'
        if direction and s['date_to'] != (datetime.now(CHINA_TZ).date()-timedelta(days=1)).isoformat():
            direction, reason = None, '调价分析须截至昨天，以免使用过期经营窗口'
        if direction and price_allowed(r,new):
            r['direction'],r['suggested_price_cents'],r['reason'] = direction,new,reason
        else:
            r['reason'] = reason if not direction else ('建议价按分取整后与原价相同' if new == old else f'符合经营筛选，但成本、价格边界、毛利或{RULES["cooldown_hours"]}小时冷却条件不满足')
        for k in ('last_price_changed_at','observed_at'):
            r[k] = r[k].isoformat() if r[k] is not None else None
        result.append(r)
    return result


def price_exclusion(r, s):
    """解释原有涨降价联合条件；只读，不改变候选筛选或审批条件。"""
    if r['direction']:
        return r['reason']
    q, prev, used, stock, days = (r['sold_qty'], r['previous_qty'], r['consumed_qty'],
                                  r['available_qty'], s['days'])
    minimum = RULES['minimum_sales_units']
    growth = RULES['growth_percent']
    tight, high = RULES['tight_cover_days'], RULES['high_cover_days']
    up, down = [], []
    if q < minimum:
        up.append(f'本期单品销量 {q} < {minimum}')
    if prev == 0:
        up.append('上期无单品销量，无法计算增长率')
    elif q * 100 < prev * (100 + growth):
        up.append(f'销量增长未达 {growth}%')
    if not used:
        up.append('本期无库存消耗，覆盖天数不可计算')
    elif stock * days > tight * used:
        up.append(f'库存覆盖超过 {tight} 天')
    if prev < minimum:
        down.append(f'上期单品销量 {prev} < {minimum}')
    if q * 100 > prev * (100 - growth):
        down.append(f'销量下降未达 {growth}%')
    if stock <= 0:
        down.append('当前无库存')
    if used and stock * days < high * used:
        down.append(f'库存覆盖不足 {high} 天')
    if up and down:
        return '涨价未满足：' + '；'.join(up) + '。降价未满足：' + '；'.join(down) + '。'
    if s['date_to'] != (datetime.now(CHINA_TZ).date() - timedelta(days=1)).isoformat():
        return '调价窗口未截至昨天；仅可查看历史经营数据。'
    # 联合经营条件已通过：说明具体价格限制，但不暴露原始成本数值。
    old = r['price_cents']
    step = RULES['price_step_percent'] if not up else -RULES['price_step_percent']
    new = (old * (100 + step) + 50) // 100
    cost = r['estimated_cost_cents']
    blocked = []
    if old <= 0 or new <= 0 or old == new:
        blocked.append('价格无有效变动（按分取整）')
    if cost is None:
        blocked.append('缺少可靠的估算成本')
    elif (new - cost) * 100 < new * RULES['minimum_margin_percent']:
        blocked.append(f"建议价毛利率未达 {RULES['minimum_margin_percent']}%")
    if abs(new-old)*100 > old*RULES['max_change_percent']:
        blocked.append(f"单次变动超过 {RULES['max_change_percent']}%")
    if not r['min_price_cents'] <= new <= r['max_price_cents']:
        blocked.append('建议价超出允许价格区间')
    if r['last_price_changed_at'] is not None:
        changed = datetime.fromisoformat(r['last_price_changed_at'])
        observed = datetime.fromisoformat(r['observed_at'])
        if observed-changed < timedelta(hours=RULES['cooldown_hours']):
            blocked.append(f"距上次调价不足 {RULES['cooldown_hours']} 小时")
    return '经营条件满足，但：' + '；'.join(blocked) if blocked else r['reason']


def rule_diagnostics(rows, s, name):
    """总部确定性页面显示全部受检 SKU 的筛选依据，不增加模型上下文。"""
    details = []
    for r in rows:
        target = (r['consumed_qty'] * RULES['target_cover_days'] + s['days'] - 1) // s['days']
        if name == 'replenishment':
            matched = r['replenish_qty'] > 0
            if matched:
                reason = f"目标库存 {target}，当前 {r['available_qty']}，缺口 {r['replenish_qty']} 件。"
            elif not r['consumed_qty']:
                reason = '本期无库存消耗，无法按历史消耗推算补货；低库存仍应结合库存预警查看。'
            else:
                reason = f"当前库存 {r['available_qty']} 已达到 {RULES['target_cover_days']} 天目标库存 {target}，无需按此规则补货。"
        else:
            matched = bool(r['direction'])
            reason = price_exclusion(r, s)
        keys = ('store_id','store_name','product_id','product_name','sku','sold_qty','previous_qty',
                'consumed_qty','available_qty','cover_days')
        details.append({**{k:r[k] for k in keys}, 'matched':matched, 'reason':reason,
                        'target_qty':target if name == 'replenishment' else None})
    details.sort(key=lambda r: (not r['matched'], r['store_id'], r['product_id']))
    return {'examined':len(details),'matched':sum(r['matched'] for r in details),
            'items':details[:100],'truncated':len(details)>100}


def tool_result(db, s, name, include_diagnostics=False):
    all_rows = metrics(db,s)
    rows = all_rows
    if name == 'replenishment':
        rows = sorted((r for r in rows if r['replenish_qty']>0),key=lambda r:-r['replenish_qty'])
    elif name == 'price_candidates':
        # 优先展示有较多近期销量依据的候选；同销量按门店与 SKU 稳定排序。
        rows = sorted((r for r in rows if r['direction']), key=lambda r: (-max(r['sold_qty'],r['previous_qty']),r['store_id'],r['product_id']))
    elif name == 'sku_sales':
        rows = sorted(rows,key=lambda r:-r['sold_qty'])
    else:
        raise ValueError('unknown tool')
    # 模型只接收经营汇总，不传输消费者明细或原始成本。
    keys = ['store_id','store_name','product_id','product_name','sku','sold_qty','previous_qty',
            'gross_cents','consumed_qty','available_qty','cover_days','growth_percent']
    if name == 'replenishment': keys += ['replenish_qty']
    if name == 'price_candidates': keys += ['price_cents','price_version','suggested_price_cents','direction','reason']
    result = {'scope':s,'total':len(rows),'items':[{k:r[k] for k in keys} for r in rows[:50]],
            'truncated':len(rows)>50,'rules':RULES,
            'metric_notes':'单品销量及优惠前金额不含套餐；库存消耗包含套餐组成快照；库存为当前快照；无消耗时覆盖天数不可计算；上期销量为零时增长率不可计算（null 不是零）；调价候选按相邻两期较高销量降序；不推断价格因果效应。'}
    if include_diagnostics and name in ('replenishment', 'price_candidates'):
        result['diagnostics'] = rule_diagnostics(all_rows, s, name)
    return result
