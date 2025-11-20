# 天坛神内 CRF 自动抽取

## 一、项目背景与需求总结

天坛神经内科需要从住院病历（电子病历 PDF/图片/Word/数据）中自动抽取信息，并自动填写自身免疫性脑炎（VAE）CRF 表（如你上传的 CRF Template 1.0）。


## 二、总体技术方案

### ⭐ 核心整体思路：
OCR → 文本 LLM 抽取（主干） + VLM（增强）
> CRF 字段抽取是“精确结构化抽取任务”，而非视觉推理任务。 
> 需要极其稳定的文本理解与规则。OCR + LLM 的可控性远远高于 VLM。

1. 主干：OCR + LLM:
   - OCR → 文本分块 → LLM 信息抽取 
   - 负责 90% 抽取（病史、体征、既往史、系统性疾病、实验室结果…）


2. VLM 作为增强用于：
   - 避免 OCR 错误
   - 处理图片中的非结构化格式
   - 一些小文本区域 OCR 很差
   - 等...



## 三、详细技术方案

### 1. 文档预处理（超长 CRF 必须用“分块策略”）

所有的CRF字读啊已经存在，可以直接使用。
- CRF 表字段路径`TiantanShennei/datasets/CRF-schema.json`

### 2. OCR 识别图片内容，VLM辅助提取关键信息

### 3. CRF 字段级路由（Field Routing）

大模型/系统必须先判断：这张图属于 CRF 的哪个部分
再把 OCR 文本送入对应的 JSON Schema Prompt 中解析。

- CRF 表路径：`TiantanShennei/datasets/CRF-schema.json` 


### 4. 字段抽取（按各字段 Schema 调用 LLM）

### 5. 合并成一个完整 CRF JSON

## 四、技术实现细节

### 1. 原始输入数据

原始的病例信息放在 `datasets/raw` 目录下

```tree
TiantanShennei/datasets/raw/汪国义LGI1
├── 9.jpg
├── 8.jpg
├── 7.jpg
...
```

### 2. OCR

使用 deepseek ocr 预处理，处理后的放在 `datasets/ocr`目录下的`result.mmd`文件中

```tree
TiantanShennei/datasets/ocr
├── 汪国义LGI1
│   ├── 9.txt
│   │   ├── result_with_boxes.jpg
│   │   ├── result.mmd
│   │   └── images
│   ├── 8.txt
│   │   ├── result_with_boxes.jpg
│   │   ├── result.mmd
│   │   └── images
│   ├── 7.txt
│   │   ├── result_with_boxes.jpg
│   │   ├── result.mmd
│   │   └── images
...
```

### 3. VLM 抽取关键信息

使用 qwen-vl 预处理，处理后的放在 `datasets/vlm`目录下的`*.md`文件中

```tree
TiantanShennei/datasets/vlm
└── 汪国义LGI1
    ├── 46.md
    ├── 34.md
    ├── 2.md
...
```

### 4. LLM调用

使用LLM服务来完成字段路由分类、字段抽取等核心功能

```python
import requests
from colorama import init, Fore, Back, Style
# init(autoreset=True)  # 初始化，并且设置颜色设置自动恢复
red_color = Fore.LIGHTRED_EX
yellow_color = Fore.LIGHTYELLOW_EX
end_color = Fore.RESET + Back.RESET + Style.RESET_ALL

host =  "116.115.69.238"
model = "qwen3-30B-A3B"
port = 7944

def generate(input, model, port, history=[], host="116.115.69.238", temperature=0.01, top_p=0.1, system=None):
    conversation = []

    if system is not None:
        conversation.append({'role': 'system', 'content': system})
    else:
        conversation.append({'role': 'system', 'content': "You are a helpful assistant."})

    for query_h, response_h in history:
        conversation.append({'role': 'user', 'content': query_h})
        conversation.append({'role': 'assistant', 'content': response_h})

    conversation.append({'role': 'user', 'content': input})

    data = {
        "model": model,
        "stream": False,
        "top_p": top_p,
        "temperature": temperature,
        # "max_tokens": max_tokens,
        "chat_template_kwargs": {
            "enable_thinking": False
        },
        "messages": conversation
    }
    url = f"http://{host}:{port}/v1/chat/completions"
    headers = {"Content-Type": "application/json"}
    try:
        response = requests.request("POST", url, headers=headers, json=data, stream=False, timeout=300)
        response = response.json().get("choices")[0]["message"]

        # answer_reasoning = response["reasoning_content"] if "reasoning_content" in response else ""
        answer = response["content"]
    except Exception as e:
        print(yellow_color, f"Error during request: {e}", end_color)
        return ""

    print(red_color, answer, end_color)

    return answer
```