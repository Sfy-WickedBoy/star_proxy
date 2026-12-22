# IP 地区库

[IP Geolocation by DB-IP](https://db-ip.com/) · [DB-IP Country Lite](https://db-ip.com/db/download/ip-to-country-lite) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

本项目将 [sapics/ip-location-db 提供的 DB-IP Country Lite 分表](https://github.com/sapics/ip-location-db/tree/main/dbip-country) 转换为只读二分查找索引，按起始地址存储两位地区代码并标记空段，再以 gzip 压缩。未添加客户资料。IP 归属为估计值，可能与用户实际位置不同。

当前数据为 `@ip-location-db/dbip-country` 版本 `3.0.202612011044`，月份为 2026-12。输入文件的 SHA-256 如下。

| 源文件 | SHA-256 |
| --- | --- |
| dbip-country-ipv4.csv | `939069c666b51088e3dcc5d5859cf553bd3066d6ef425c1fa36b96abb14eaa62` |
| dbip-country-ipv6.csv | `d8cfa8331d5588487c085b17eeb589bbccecbd6b58db1c96e19cec560561f4d7` |

更新时将同一版的两张 CSV 与 package.json 放入独立目录，在 backend 目录离线运行以下命令。核对来源、版本、哈希和许可，更新本说明，运行地区检测测试并随服务一起发布。运行时不会下载数据或查询外部服务。

```sh
python -m scripts.build_risk_countries /path/to/dbip-country app/data/dbip-country.gz
```
