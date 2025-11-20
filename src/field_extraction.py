"""
字段抽取模块
根据路由结果和Schema定义，从OCR/VLM文本中抽取具体字段值
"""

import json
from typing import Dict, List, Any, Optional, Tuple, Union
from pathlib import Path

from utils.llm_client import LLMClient
from utils.schema_parser import SchemaParser
from utils.data_loader import DataLoader


class FieldExtractor:
    """字段抽取器"""
    
    def __init__(
        self,
        llm_client: LLMClient = None,
        schema_parser: SchemaParser = None,
        data_loader: DataLoader = None
    ):
        """
        初始化字段抽取器
        
        Args:
            llm_client: LLM客户端实例
            schema_parser: Schema解析器实例
            data_loader: 数据加载器实例
        """
        self.llm_client = llm_client or LLMClient()
        self.schema_parser = schema_parser or SchemaParser()
        self.data_loader = data_loader or DataLoader()
    
    def _build_extraction_prompt(self, category: str, subcategory: str, ocr_text: str, vlm_text: str, schema_json: str) -> str:
        """
        构建字段抽取提示词
        
        Args:
            category: 大类名称
            subcategory: 子类名称
            ocr_text: OCR文本
            vlm_text: VLM文本
            schema_json: Schema JSON字符串
            
        Returns:
            str: 构建的提示词
        """
        prompt = f"""你是一名专业的医疗信息结构化抽取专家。请根据 OCR 与 VLM 文本内容，严格按照 CRF Schema 提取对应字段值。

# 当前任务
- 分类：{category} - {subcategory}

# CRF Schema（必须严格遵守结构，不允许改变字段及其类型）
```json
{schema_json}

# 统一抽取规则
1. 结构约束
    - 必须严格保持 Schema 结构和层级，不能新增、删除、重命名字段。
    - 无信息的字段保持默认值（字符串空值 “”，布尔值 false，空列表 []）。
    - 禁止生成 Schema 未定义的字段。
    - 不确定时保持默认值（”” / false）。
2. 字段类型规则：字符串字段 (””)：填入明确的数值、时间或文字描述。例：
    - “体温 38.5℃” → "体温": "38.5"
    - “入院日期 2024-09-01” → "入院日期": "2024-09-01"
    - 布尔字段 (true/false)：表示“是否发生 / 是否完成 / 是否选中”。
    - true：文本中明确提到该项或其同义词（例如 “发热”、“阳性”、“完成”、“有”、“发现异常”）。
    - false：未提及或出现否定表达（如 “无”、“未”、“阴性”、“未完成”）。
    - 未出现 → 保持 false。
    - 数值提取：
    - 仅提取数值部分（去除单位与符号）。
    - 示例：“钠 132.1mmol/L” → "钠(mmol/L)": "132.1"
    - 日期字段：
    - 标准化为 “YYYY-MM-DD” 或 “YYYY年MM月DD日”。
3. 列表字段规则
    - 如果 Schema 中某字段为 列表类型（例如“用药列表”、“复查记录”、“检查记录”）：
    - 若文本出现多个记录，按**时间顺序（从早到晚）**追加到列表中。
    - 每条记录为一个对象（Object），键名与 Schema 中定义一致。
    - 未出现 → 保持 Schema 原始列表 []
4. 嵌套结构规则
	- 若上级对象存在 "是否有" 或 "是否完成"：
	- 当任意子字段有内容时 → "是否有": true
	- 当所有子字段为空时 → "是否有": false
5. 输出要求
	- 只输出 JSON，不添加任何说明或 Markdown。
	- JSON 必须符合 Schema 的结构和类型，不允许改变schema的结构字段。
	- 若原始字段类型为列表（如治疗>急性期治疗>免疫相关药物治疗>用药列表），请按时间顺序追加。
	- 无信息字段保持默认值，不得省略。
	
---

# 输入文本
## VLM文本
{vlm_text if vlm_text else "无"}

# 输出（不可以改变CRF Schema的结构）
"""
        return prompt
    
    def _check_contains_relevant_info(self, ocr_text: str, vlm_text: str, schema_json: str = "{}") -> bool:
        """
        预检查：判断OCR和VLM文本是否包含当前schema相关的信息
        
        Args:
            ocr_text: OCR文本
            vlm_text: VLM文本
            
        Returns:
            bool: 如果包含相关信息返回True，否则返回False
        """
        system_prompt = """你是一名严格的医疗结构化数据判断专家。

你的唯一任务是判断输入文本中是否包含可用于填写指定 CRF Schema 的信息。
你不会抽取字段，也不会生成解释或内容扩展。

### 行为规范：
1. 你必须仅依据 Schema 的字段含义来判断是否“包含相关信息”。
2. 如果文本中出现了任何与 Schema 字段直接相关的内容（字段名、数值、时间、阳性/阴性、药物、诊断、体征等），你应回答“是”。
3. 如果文本中没有任何与 Schema 字段相关的内容（仅为空白页、签名、页码、说明性话语、与病历无关文字等），你应回答“否”。
4. 不得联想、推测或进行内容扩写。
5. 输出必须严格为 **“是”** 或 **“否”**，不能包含任何标点、说明或其他文字。

### 输出格式要求：
- 仅输出两个字之一：“是” 或 “否”。
- 不得输出任何其他内容。"""
        prompt = f"""### 任务
判断输入文本中是否包含当前 Schema 定义的任意字段信息。

### 当前 Schema 定义
```json
{schema_json}

### 输入文本
{vlm_text if vlm_text else "无"}

### 输出格式（严格要求）
仅输出：是或否

---

输出：
"""
        result = self.llm_client.generate(
            prompt,
            system=system_prompt,
            temperature=0.01,
            verbose=False
        )

        return True if "是" in result else False

    
    def extract_fields(self, category: str, subcategory: str, ocr_text: str, vlm_text: str = None) -> Dict[str, Any]:
        """
        抽取字段
        
        Args:
            category: 大类名称
            subcategory: 子类名称
            ocr_text: OCR文本
            vlm_text: VLM文本
            
        Returns:
            Dict: 抽取的字段JSON
        """
        # 获取Schema
        schema_str = self.schema_parser.format_schema_for_prompt(category, subcategory)

        # 预检查：判断是否包含相关信息
        if not self._check_contains_relevant_info(ocr_text or "", vlm_text or "", schema_str):
            print(f"  跳过: {category} > {subcategory} (文本中不包含相关信息)")
            return {}

        # 构建提示词
        prompt = self._build_extraction_prompt(category, subcategory, ocr_text or "", vlm_text or "", schema_str)
        
        # 调用LLM
        system_prompt = "你是一个专业的医疗信息抽取助手，擅长从病历中精确抽取结构化信息。"
        
        try:
            result = self.llm_client.generate_json(
                prompt,
                system=system_prompt,
                temperature=0.01,
                verbose=False
            )
            
            if not result:
                print(f"  警告: {category} > {subcategory} 抽取结果为空，可能是JSON解析失败")
            
            return result if result else {}
        
        except Exception as e:
            print(f"  错误: {category} > {subcategory} 字段抽取出错: {e}")
            import traceback
            print(f"  错误详情: {traceback.format_exc()}")
            return {}

