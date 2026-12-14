# 备份、恢复和迁移

[返回项目首页](../README.md) · [网络与部署](DEPLOYMENT.md)

- `python -m capsule manage backup diary.capsule-backup` 创建在线 SQLite 快照，包含日记、互动、草稿、图片、实例配置和密钥。请将备份保存在受限目录。
- `python -m capsule --data recovered manage restore diary.capsule-backup` 恢复到新目录或空目录。恢复会重新生成会话签名密钥，伴侣与创作者需重新登录。
- `python -m capsule --data recovered manage doctor` 在停服状态检查恢复后的数据库、外键、密钥、目录写入和网络监听。
- 升级旧实例时先停服并备份，将原数据目录保持原位，替换源码后运行 `manage upgrade`。应用会升级到支持封面、草稿和原始照片的结构，同时保留原有信件、评论、爱心与照片。原始文件从未存储的旧照片，导出时使用现有 WebP。

