# 会员空间平台 · 资源筛选项与分面计数接口

本仓库实现会员空间平台「资源大厅」的筛选项聚合接口 `GET /api/mini/resources/facets`，以及与之共用同一套查询构造的列表接口 `GET /api/mini/resources`。核心语义是分面自排除：某一分组只受其他分组条件影响，自身维度的选中值不参与该组的计数，因此前端可以据此把计数为 0 的选项置灰。

## 1. 目录结构

```
app/
  api/
    deps.py               依赖注入：会话、缓存、当前时间、筛选参数解析
    events.py             内部事件入口 POST /api/internal/resource-events
    resources.py          两个对外接口：facets 与列表
  asgi.py                 ASGI 入口（uvicorn 使用）
  cache.py                FacetCache：Redis 键、TTL 与事件失效
  clock.py                UTC 时间工具
  config.py               环境变量配置（DATABASE_URL / REDIS_URL 必填）
  constants.py            分类、类型、缓存常量
  events.py               事件名校验与缓存失效
  facets.py               分面计数查询
  filters.py              筛选参数归一化与缓存指纹
  main.py                 create_app 应用工厂
  models.py               SQLAlchemy 2 模型
  queries.py              统一查询构造与计数
  schemas.py              Pydantic 响应模型
alembic/                  数据库迁移（PostgreSQL 16 上建表）
tests/                    pytest 用例、独立计数 oracle、真库夹具
scripts/                  变异测试、验收日志、Redis/排序取证脚本
docs/checks/              实测证据日志
```

## 2. 分面接口

`GET /api/mini/resources/facets`

| 参数 | 说明 |
| --- | --- |
| `type` | 资源类型，可重复或逗号分隔：`supply`、`demand` |
| `category` | 分类编码，8 个固定分类之一 |
| `industry` | 行业标签编码，可重复或逗号分隔 |
| `street` | 街道编码，可重复或逗号分隔 |
| `q` | 标题关键字 |
| `site_id` | 站点 UUID |

响应字段：`types`（供给/需求）、`categories`（8 个固定分类，顺序固定）、`industry_tags`（在架资源使用次数前 30）、`streets`（含在架资源的街道，带 `code`、`name`、`district`、`count`），每项都带 `count`，外加 `total`。

计数规则：

- `types` 组忽略 `type` 条件，只受分类、行业、街道、关键字、站点约束。
- `categories` 组忽略 `category` 条件，选中的分类不会压低本组计数，本组始终展示全集口径。
- `industry_tags` 组忽略 `industry` 条件，但接受分类条件，所以选中分类 A 后只统计 A 下的资源。
- `streets` 组忽略 `street` 条件。
- `total` 应用全部条件，口径与列表接口一致，供「查看 N 条」使用。

实现上每一组都以 `build_resource_query(filters, exclude={本组})` 构造子查询，选择不同的组只是替换 `exclude` 集合，没有第二套计数逻辑。

## 3. 列表接口

`GET /api/mini/resources` 接受完全相同的筛选参数，另有 `page`、`page_size`。`total` 来自 `queries.count_resources(session, filters)`，`exclude` 为空集，与分面接口的 `total` 调用同一函数，因此两个接口在相同参数下的总数逐位相等。列表按发布时间倒序、空值靠后、同时间以 id 升序稳定分页，返回字段不含组织标识、企业信息与联系方式。

## 4. 缓存与失效

- 缓存键：`mini:facets:e{epoch}:{fingerprint}`，`fingerprint` 是归一化后参数列表（排序、去重、逗号拆开）的 SHA-256。参数顺序不同、写法不同但语义相同时命中同一键。
- 有效期：600 秒，写入使用 `SET key value EX 600`。
- 命中标记：响应头 `X-Facet-Cache: hit` 或 `miss`，另有 `X-Facet-Key` 便于排查。
- 失效：`POST /api/internal/resource-events` 接收 `resource.published`、`resource.unpublished`、`resource.expired`、`resource.deleted` 四类事件，先自增 `mini:facets:epoch`（使所有旧键逻辑失效），再 `SCAN` 匹配 `mini:facets:e*:*` 逐个删除，返回删除数量。事件接口不修改业务表，业务表由资源服务在投递事件前完成写入。
- 其它命名空间的键不受影响；迁移期并存的新旧键由 TTL 兜底。

事件接口可选 `X-Internal-Token` 校验，配置了 `INTERNAL_EVENT_TOKEN` 才会开启；未配置时按内网信任处理，便于本地联调。Redis 客户端固定使用 RESP2（`protocol=2`），因为 RESP3 的 `HELLO` 握手在 Redis 3.x 上会报 `unknown command`。

## 5. 运行

```
python -m pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://$DB_USER:$DB_PASSWORD@$DB_HOST:5432/resource_hall
export REDIS_URL=redis://$REDIS_HOST:6379/0
python -m alembic upgrade head
python -m uvicorn app.asgi:app --port 8000
```

Windows PowerShell 用 `$env:DATABASE_URL='...'`、`$env:REDIS_URL='...'` 设置同样的变量。两个变量都是必填：缺少任意一个时 `load_settings()` 直接抛 `RuntimeError`，进程不会退化到进程内缓存或内存数据库，避免把替身当成生产依赖。

## 6. 测试

```
python -m pytest -q
python scripts/mutation_check.py
python scripts/acceptance_report.py
python scripts/acceptance_log.py
python scripts/redis_evidence.py
python scripts/order_evidence.py
python scripts/db_evidence.py
```

测试直接连订单约定的生产依赖，不使用替身：

- `DATABASE_URL` 指向 PostgreSQL 16，表由 `alembic upgrade head` 迁移链建立（夹具里先 `DROP TABLE ... CASCADE` 再跑迁移，绝不调用 `Base.metadata.create_all`）；
- `REDIS_URL` 指向真实 Redis，缓存读写、TTL 与事件失效都走 `redis-py` 真实连接；
- 会话级夹具用 `before_cursor_execute` 统计 SELECT 次数，缓存命中时断言 SQL 不再回源。

`pytest` 覆盖三条验收标准：分面自排除（逐分类、逐维度）、缓存命中与事件失效、`total` 与列表一致。`scripts/mutation_check.py` 会复制一份工程到临时目录，注入 6 种典型错误实现后重跑用例，用来证明这些用例不是形状测试；`scripts/acceptance_report.py` 输出固定字段的机器可读验收记录。

实测证据见 `docs/checks/`：`06-acceptance-pg16.log`（67 passed，PostgreSQL 16.2 + Redis 3.0.504）、`07-alembic-pg16.log`（Context impl PostgresqlImpl）、`08-indexes-pg16.log`（psql \d 表与索引）、`09-redis-cache.log`（真实键名、TTL 600、二次命中、事件 DEL 的 MONITOR 原始行）、`10-order-pg16.log`（并列名次按编码升序）。

## 7. 依赖

| 组件 | 运行与测试所用 |
| --- | --- |
| 数据库 | PostgreSQL 16（`psycopg` 驱动，软删除用时间比较） |
| 缓存 | Redis（`redis-py`，RESP2 协议） |
| 迁移 | Alembic，`upgrade head` 建表 |
| 事件源 | 资源服务通过内部 HTTP 接口推送 |
| 时间 | 系统时间；测试注入固定 `now_provider` |

没有引入任何向境外发送数据的 SDK；数据库密码、Redis 地址、事件令牌全部只从环境变量读取，代码内不写默认凭据。

## 8. 已知限制

- 一次分面请求会发出 5 条聚合查询（四种分组加总数），高并发下建议在数据库侧合并为单条 `UNION ALL` 或对热点参数组合做物化。
- 缓存按参数组合存储，参数组合极多时键数量会增长，由 600 秒 TTL 与事件失效兜底；未实现按热度淘汰。
- 事件失效是命名空间级广播，清空全部参数组合；资源量很大时可以细化为按标签前缀删除，代价是键结构需要携带标签。
- 行业标签截断到 30 条，排序为计数降序、编码升序；同计数时按编码升序稳定，但业务上不承诺其它顺序含义。
- 列表接口使用偏移分页，深分页在超大结果集上会变慢，后续可换游标。
- 分面缓存不区分租户站点之外的权限维度，若未来引入按用户可见范围过滤，需要在缓存键中加入该范围。
