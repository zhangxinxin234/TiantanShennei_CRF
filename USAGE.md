# CRF自动抽取系统使用说明

## 项目结构

```
TiantanShennei/
├── datasets/
│   ├── raw/              # 原始病历图片
│   ├── ocr/              # OCR识别结果
│   ├── vlm/              # VLM提取结果
│   ├── categorized/      # 按分类组织的文件
│   ├── results/          # 最终CRF结果
│   └── CRF-schema.json   # CRF字段定义
├── src/
│   ├── utils/            # 工具模块
│   │   ├── llm_client.py        # LLM客户端
│   │   ├── schema_parser.py     # Schema解析器
│   │   └── data_loader.py       # 数据加载器
│   ├── field_routing.py         # 字段路由
│   ├── field_extraction.py      # 字段抽取
│   ├── result_merger.py         # 结果合并
│   ├── main.py                  # 主程序
│   ├── web_ui.py                # Web界面
│   └── config.yaml              # 配置文件
└── readme.md
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 准备数据

确保数据已按照以下结构组织:

- `datasets/raw/<患者名>/` - 原始图片(.jpg)
- `datasets/ocr/<患者名>/<图片编号>.txt/result.mmd` - OCR结果
- `datasets/vlm/<患者名>/<图片编号>.md` - VLM结果

### 3. 运行完整流程

#### 方式1: 命令行（推荐）

处理单个患者:
```bash
cd src
python crf_extractor.py --patient 汪国义LGI1111
```

处理所有患者:
```bash
python crf_extractor.py --all
```

自定义LLM服务器:
```bash
python crf_extractor.py --patient 汪国义LGI1111 --host 192.168.1.100 --port 8080
```

#### 方式2: Web界面

```bash
cd src
python web_ui.py
```

然后在浏览器中访问 http://localhost:7860

### 4. 查看结果

所有结果保存在 `datasets/results/<患者名>/` 目录下:

- `CRF.json` - 最终的完整CRF数据
- `routing_report.md` - 路由报告（图片分类结果）
- `extraction_results.json` - 字段抽取结果
- `merge_report.md` - 合并报告（包含完整度统计）

## 分步运行

如果需要分步执行或调试，可以单独运行各模块:

### 步骤1: 字段路由

```bash
cd src
python field_routing.py 汪国义LGI1111
```

这会:
- 判断每张图片属于CRF的哪个部分
- 将图片按分类组织到 `datasets/categorized/<患者名>/` 目录
- 生成路由报告

### 步骤2: 字段抽取

```bash
python field_extraction.py 汪国义LGI1111
```

这会:
- 从每个分类的图片中抽取具体字段
- 保存抽取结果到各分类目录
- 生成抽取结果汇总

### 步骤3: 结果合并

```bash
python result_merger.py 汪国义LGI1111
```

这会:
- 合并所有字段抽取结果
- 生成完整的CRF JSON文件
- 验证CRF完整性
- 生成合并报告

## 细粒度分类说明

系统支持对大表进行细粒度分类，以提高抽取准确性:

### 实验室检查
- 本次发病相关血清免疫学相关检查
- 本次发病脑脊液检查
- 自身抗体及病毒学检测
- 病原学检测

### 辅助检查
- 治疗前头MRI
- 脑电图
- PET_CT
- 胸部CT
- 肌电图
- PET_MR
- 肿瘤筛查阳性发现
- 活检手术

### 治疗后(出院前)复查
- 头MRI
- 复查腰穿和自身抗体

### 诊断
- 入院诊断
- 出院诊断

### 治疗
- 急性期治疗-免疫相关药物
- 急性期治疗-血浆置换
- 急性期治疗-血液吸附
- 急性期治疗-其他治疗
- 缓解期免疫治疗

## 配置说明

编辑 `src/config.yaml` 可以自定义各种参数:

```yaml
# LLM服务配置
llm:
  host: "116.115.69.238"
  port: 7944
  model: "qwen3-30B-A3B"
  temperature: 0.01

# 路由配置
routing:
  confidence_threshold: 0.6  # 置信度阈值

# 其他配置...
```

## 常见问题

### Q: 如何跳过某些步骤？

A: 使用 `--skip-routing` 或 `--skip-extraction` 参数:

```bash
# 跳过路由（使用已有路由结果）
python crf_extractor.py --patient 汪国义LGI1111 --skip-routing

# 跳过抽取（使用已有抽取结果）
python crf_extractor.py --patient 汪国义LGI1111 --skip-extraction
```

### Q: 如何查看中间结果？

A: 检查以下目录:
- `datasets/categorized/<患者名>/` - 分类后的文件
- 每个分类目录下的 `*_metadata.json` - 路由元数据
- 每个分类目录下的 `*_extracted.json` - 抽取结果

### Q: 如何处理路由错误？

A: 
1. 查看 `datasets/results/<患者名>/routing_report.md` 确认路由结果
2. 如果某些图片分类错误，可以手动移动文件到正确的分类目录
3. 然后使用 `--skip-routing` 参数重新运行抽取和合并

### Q: 如何提高抽取准确性？

A:
1. 调整 `config.yaml` 中的 `temperature` 参数（更低 = 更稳定）
2. 确保OCR和VLM结果质量良好
3. 对于复杂字段，可以在 `field_extraction.py` 中自定义提示词

## Python API使用

也可以在Python代码中直接使用:

```python
from src.crf_extractor import CRFExtractor

# 创建抽取器
extractor = CRFExtractor(
    llm_host="116.115.69.238",
    llm_port=7944
)

# 处理单个患者
result = extractor.extract_patient_crf("汪国义LGI1111")

print(f"完整度: {result['validation']['completeness']:.1%}")
print(f"CRF文件: {result['crf_file']}")

# 批量处理
results = extractor.extract_multiple_patients()
```

## 技术支持

如有问题，请查看:
1. `readme.md` - 项目总体说明
2. `.cursor/plans/crf-ce17419a.plan.md` - 详细实现计划
3. 各模块的源代码注释

