# Claude Skills 目录结构说明

## 正确的目录结构

Claude Skills 应该放在以下位置：

Windows:
```
C:\Users\你的用户名\.claude\
└── skills\
    ├── paper-reproduction.md          # ✅ 正确：skill文件直接放在skills目录
    ├── commit.md                      # 其他skills
    └── frontend-design.md
```

macOS/Linux:
```
~/.claude/
└── skills/
    ├── paper-reproduction.md
    └── ...
```

## ⚠️ 常见错误结构

```
❌ 错误1：创建了子文件夹
~/.claude/skills/
└── paper-algo-reproduction/          # ❌ 不要创建子文件夹
    └── paper-algo-reproduction-skill.md

❌ 错误2：文件名后缀
paper-algo-reproduction-skill.md      # ❌ 太长
paper-reproduction.md                 # ✅ 简洁清晰

❌ 错误3：文件名包含下划线
paper_algo_reproduction.md            # 不推荐
paper-reproduction.md                 # ✅ 推荐
```

## 正确的步骤

1. 找到你的用户主目录：
   - Windows: `C:\Users\你的用户名\`
   - macOS/Linux: `~`

2. 创建 `.claude` 和 `skills` 文件夹（如果不存在）：
   ```bash
   # Windows (PowerShell)
   mkdir $env:USERPROFILE\.claude\skills -Force

   # macOS/Linux
   mkdir -p ~/.claude/skills
   ```

3. 将 skill 文件复制到 skills 目录并**重命名**：
   ```
   原文件名：paper-algo-reproduction-skill.md
   新文件名：paper-reproduction.md
   ```

4. 文件内容格式检查：
   - 第一行必须是：`# Skill Name`
   - Description 部分要有清晰的描述
   - 文件名会作为触发词（可以设置别名）

## 文件命名建议

好的 skill 文件名：
- `paper-reproduction.md`  ✅
- `commit.md`              ✅
- `review-pr.md`           ✅
- `frontend-design.md`     ✅

不好的 skill 文件名：
- `my_skill_for_paper_reproduction.md`  ❌ 太长
- `skill.md`                            ❌ 太通用
- `paper algo reproduction.md`          ❌ 有空格
