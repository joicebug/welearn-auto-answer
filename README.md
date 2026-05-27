# WE Learn 自动答题脚本

WE Learn（上海外语教育出版社在线学习平台）自动答题脚本，支持所有题型。

## 功能

- ✅ 单选题 (choice)
- ✅ 多选题 (multichoice)
- ✅ 填空题 (filling)
- ✅ 长填空 (fillinglong)
- ✅ 段落翻译 (result)
- ✅ 写作题 (writing) — DeepSeek AI 自动生成
- ✅ 自动扫描课程所有练习
- ✅ 自动跳过已完成和指定类型的练习

## 依赖

```bash
pip install DrissionPage beautifulsoup4 lxml requests
```

## 使用

### 1. 配置 API Key（写作题需要）

设置环境变量：

```powershell
# Windows PowerShell
$env:DEEPSEEK_API_KEY = "你的DeepSeek API Key"
```

```bash
# Linux / macOS
export DEEPSEEK_API_KEY="你的DeepSeek API Key"
```

如果不设置，写作题会使用内置的备用范文。

### 2. 修改课程参数

编辑 `welearn.py` 中的 `Cfg` 类：

```python
@dataclass
class Cfg:
    cid: str = "2420"        # 课程 ID
    classid: str = "694332"  # 班级 ID
    sco: str = "3-4-5"       # 练习编号
    browser: str = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
```

### 3. 运行

```bash
python welearn.py
```

两种模式：
- **模式 1**：单练习模式 — 只处理当前页面的练习
- **模式 2**：自动扫描模式 — 从课程主页扫描所有未完成练习

## 注意事项

- 需要先手动登录 WE Learn 网站
- 需要安装 Edge 浏览器（或修改 `browser` 路径为 Chrome）
- 仅供学习参考，请合理使用

## License

MIT
