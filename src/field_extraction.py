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
    
    def _build_extraction_prompt(self, category: str, subcategory: str, ocr_text: str, vlm_text: str, schema_json: str) -> tuple:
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
        system_prompt = """你是一名严格遵循 Schema 结构的医疗信息抽取专家。

### 职责
你的任务是：根据 OCR 和 VLM 提取的文本，在不改变任何结构的前提下，补全 Schema 中的字段值。

### 行为准则
1. 不允许新增、删除、重命名字段，也不能调整层级。
2. 所有字段的类型和层级必须与 Schema 完全一致。
3. 若字段为列表类型，只能向现有列表中追加对象，不得创建新列表或重复字段。
4. 若某字段没有对应信息，保持默认值（字符串为空，布尔为 false，列表为空）。
5. 输出必须为合法 JSON，且仅包含 Schema 中定义的字段。
6. 输出不得包含解释、说明或 Markdown，仅保留 JSON。

### 统一抽取规则
1. 结构约束
    - 输出的 JSON 必须与 Schema 的结构完全一致。
    - 不能新增、删除、重命名字段，也不能调整层级。
    - 无信息字段保持 Schema 默认值：
    - 字符串字段：””
    - 布尔字段：false
    - 列表字段：[]
    - 不确定时保持默认值。

2. 字段类型规则
    - 字符串字段：
    - 填入明确的数值、时间或文字描述。
    - 示例：“体温 38.5℃” → "体温": "38.5"；“入院日期 2024-09-01” → "入院日期": "2024-09-01"
    - 布尔字段：
    - true：文本中明确提到该项或其同义词（如“发热”“阳性”“完成”“有”“给予”）
    - false：未提及或出现否定表达（如“无”“未”“阴性”“未完成”）
    - 未提及 → 保持 false。
    - 数值字段：
    - 仅填写数值部分（去掉单位与符号）。例如：“钠 132.1mmol/L” → "钠(mmol/L)": "132.1"
    - 日期字段：
    - 标准化为 “YYYY-MM-DD” 或 “YYYY年MM月DD日”。

3. 列表字段规则
    - 如果 Schema 中某字段为 列表类型（如“用药列表”、“检查记录”）：
    - 若文本包含多个记录，按**时间顺序（从早到晚）**追加到该列表中。
    - 每条记录结构必须与 Schema 中定义一致。
    - 禁止创建新的外层字段或重复嵌套。
    
4. 嵌套结构规则
    - 如果父级字段存在 "是否有" 或 "是否完成"：
    - 若任意子字段有值 → 设为 true；
    - 若全部为空 → 保持 false。

5. 输出规范
    - 仅输出 JSON，不得添加说明文字或 Markdown。
    - JSON 必须严格符合 Schema 的结构与类型。
    - 列表字段在有多条记录时，按时间顺序追加。
    - 无信息字段保持默认值，不得省略。

6. 互斥与逻辑约束
- 如果父级字段中包含 “无” 或 “否” 等选项（如 “系统性疾病”）：
  - 当 `"无": true` 时，所有其他子字段必须设为 false 或空字符串 ""；
  - 当任意其他子字段为 true 或有内容时，必须将 `"无"` 设为 false；
  - 例如：
    ```json
    "系统性疾病": {
      "无": false,
      "高血压": true,
      "糖尿病": false,
      "肿瘤史": { "肿瘤种类": "", "发病时间": "" },
      "其他": ""
    }
    ```
    而不是：
    ```json
    "系统性疾病": {
      "无": true,
      "高血压": true
    }
    ```
- 嵌套对象的布尔状态必须与子字段一致：
  - 若嵌套字段（如“肿瘤史”）的任意子项有值 → 上层布尔设为 true；
  - 若全部为空 → 上层保持 false 或空字符串。

7. 布尔优先级
- 互斥时遵循优先级：
  - “有明确疾病” > “无”；
  - “阳性/异常” > “阴性/未”；
  - 即若两者同时出现，取“有疾病”的状态。
"""

        prompt = f"""### CRF Schema（必须严格遵守结构，不允许改变字段及其类型）
{schema_json}

### 当前任务
#### 分类
{category} - {subcategory}

#### 输入文本
{vlm_text if vlm_text else "无"}

请根据 OCR 与 VLM 文本内容，严格按照 CRF Schema 提取对应字段值。
"""
        return system_prompt, prompt
    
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

    
    def extract_fields(self, category: str, subcategory: str, ocr_text: str, vlm_text: str = None, return_status: bool = False) -> Dict[str, Any]:
        """
        抽取字段
        
        Args:
            category: 大类名称
            subcategory: 子类名称
            ocr_text: OCR文本
            vlm_text: VLM文本
            return_status: 是否返回状态信息（用于区分预检查失败和提取失败）
            
        Returns:
            Dict: 抽取的字段JSON，如果return_status=True，则返回 {"result": {...}, "status": "success|skipped|failed|error"}
        """
        # 获取Schema
        schema_str = self.schema_parser.format_schema_for_prompt(category, subcategory)

        # # 预检查：判断是否包含相关信息
        # if not self._check_contains_relevant_info(ocr_text or "", vlm_text or "", schema_str):
        #     print(f"  跳过: {category} > {subcategory} (文本中不包含相关信息)")
        #     if return_status:
        #         return {"result": {}, "status": "skipped"}
        #     return {}

        # 构建提示词
        system_prompt, prompt = self._build_extraction_prompt(category, subcategory, ocr_text or "", vlm_text or "", schema_str)
        
        # 调用LLM
        try:
            result = self.llm_client.generate_json(
                prompt,
                system=system_prompt,
                temperature=0.01,
                verbose=False
            )
            
            if not result:
                print(f"  警告: {category} > {subcategory} 抽取结果为空，可能是JSON解析失败")
                if return_status:
                    return {"result": {}, "status": "failed"}
                return {}
            
            # 校验提取结果
            validation_result = self._validate_extraction_result(result, category, subcategory)
            if not validation_result["is_valid"]:
                if validation_result.get("errors"):
                    print(f"  警告: {category} > {subcategory} 提取结果校验发现问题:")
                    for error in validation_result["errors"]:
                        print(f"    - {error}")
                if validation_result.get("warnings"):
                    for warning in validation_result["warnings"]:
                        print(f"    - {warning}")
            
            if return_status:
                return {"result": result, "status": "success", "validation": validation_result}
            return result
        
        except Exception as e:
            print(f"  错误: {category} > {subcategory} 字段抽取出错: {e}")
            import traceback
            print(f"  错误详情: {traceback.format_exc()}")
            if return_status:
                return {"result": {}, "status": "error"}
            return {}
    
    def _validate_extraction_result(self, result: Dict[str, Any], category: str, subcategory: str) -> Dict[str, Any]:
        """
        校验提取结果与schema的一致性，并检查逻辑矛盾
        
        Args:
            result: 提取的结果
            category: 大类名称
            subcategory: 子类名称
            
        Returns:
            Dict: 校验结果 {
                "is_valid": bool,
                "errors": List[str],  # 严重错误（格式不一致、逻辑矛盾）
                "warnings": List[str]  # 警告（建议修复）
            }
        """
        errors = []
        warnings = []
        
        # 获取schema
        schema = self.schema_parser.get_category_schema(category)
        
        # 如果指定了子类，获取子类的schema
        if subcategory and subcategory != category:
            if subcategory in schema:
                target_schema = schema[subcategory]
            elif category == "治疗" and "-" in subcategory:
                # 处理"治疗"分类的特殊格式（如"急性期治疗-免疫相关药物治疗"）
                parts = subcategory.split("-", 1)
                if len(parts) == 2 and parts[0] in schema:
                    parent = schema[parts[0]]
                    if isinstance(parent, dict) and parts[1] in parent:
                        target_schema = parent[parts[1]]
                    else:
                        target_schema = schema
                else:
                    target_schema = schema
            else:
                target_schema = schema
        else:
            target_schema = schema
        
        # 如果result为空，跳过校验
        if not result:
            return {"is_valid": True, "errors": [], "warnings": []}
        
        # 递归校验结构
        def validate_structure(result_obj: Any, schema_obj: Any, path: str = "") -> None:
            """递归校验结构一致性"""
            if isinstance(schema_obj, dict):
                if not isinstance(result_obj, dict):
                    errors.append(f"路径 {path}: 期望字典类型，实际为 {type(result_obj).__name__}")
                    return
                
                # 检查是否有schema中不存在的字段
                for key in result_obj.keys():
                    if key not in schema_obj:
                        warnings.append(f"路径 {path}.{key}: 字段不在schema中，可能是新增字段")
                
                # 检查schema中的字段是否存在
                for key, schema_value in schema_obj.items():
                    current_path = f"{path}.{key}" if path else key
                    
                    if key not in result_obj:
                        # 字段缺失，但可能是正常的（如果schema中该字段有默认值）
                        continue
                    
                    result_value = result_obj[key]
                    
                    # 检查类型一致性
                    if isinstance(schema_value, dict):
                        if not isinstance(result_value, dict):
                            errors.append(f"路径 {current_path}: 期望字典类型，实际为 {type(result_value).__name__}")
                        else:
                            validate_structure(result_value, schema_value, current_path)
                    elif isinstance(schema_value, list):
                        if not isinstance(result_value, list):
                            errors.append(f"路径 {current_path}: 期望列表类型，实际为 {type(result_value).__name__}")
                        else:
                            # 校验列表中的每个元素
                            if len(result_value) > 0 and len(schema_value) > 0:
                                for i, item in enumerate(result_value):
                                    validate_structure(item, schema_value[0], f"{current_path}[{i}]")
                    else:
                        # 基本类型检查
                        schema_type = type(schema_value)
                        result_type = type(result_value)
                        if schema_type != result_type and not (isinstance(schema_value, (int, float)) and isinstance(result_value, (int, float))):
                            warnings.append(f"路径 {current_path}: 类型不匹配，期望 {schema_type.__name__}，实际 {result_type.__name__}")
            
            elif isinstance(schema_obj, list):
                if not isinstance(result_obj, list):
                    errors.append(f"路径 {path}: 期望列表类型，实际为 {type(result_obj).__name__}")
                elif len(schema_obj) > 0 and len(result_obj) > 0:
                    # 校验列表元素
                    for i, item in enumerate(result_obj):
                        validate_structure(item, schema_obj[0], f"{path}[{i}]")
        
        # 校验结构
        validate_structure(result, target_schema)
        
        # 检查互斥字段的逻辑矛盾
        def check_mutually_exclusive_fields(obj: Any, path: str = "") -> None:
            """检查互斥字段的逻辑矛盾"""
            if not isinstance(obj, dict):
                return
            
            # 检查是否有"无"字段与其他字段同时为true的情况
            if "无" in obj:
                none_value = obj["无"]
                if isinstance(none_value, bool) and none_value:
                    # "无"为true时，检查其他字段
                    other_fields = [k for k in obj.keys() if k != "无"]
                    conflicting_fields = []
                    for key in other_fields:
                        value = obj[key]
                        if isinstance(value, bool) and value:
                            conflicting_fields.append(key)
                        elif isinstance(value, str) and value.strip():
                            conflicting_fields.append(key)
                        elif isinstance(value, dict) and self._has_non_empty_value(value):
                            conflicting_fields.append(key)
                    
                    if conflicting_fields:
                        error_msg = f"路径 {path}: 逻辑矛盾 - '无'为true，但以下字段也有值: {', '.join(conflicting_fields)}"
                        errors.append(error_msg)
            
            # 检查“阳性/阴性”互斥字段，仅在两者同时为True时视为冲突
            if "阳性" in obj and "阴性" in obj:
                pos_value = obj["阳性"]
                neg_value = obj["阴性"]
                if isinstance(pos_value, bool) and isinstance(neg_value, bool):
                    if pos_value and neg_value:
                        errors.append(f"路径 {path}: 逻辑矛盾 - '阳性'与'阴性'不能同时为 true")
                else:
                    # 有时会用字符串表示
                    if str(pos_value).strip() and str(neg_value).strip():
                        warnings.append(f"路径 {path}: '阳性'与'阴性'同时存在值，请确认是否冲突")
            
            # 递归检查嵌套对象
            for key, value in obj.items():
                current_path = f"{path}.{key}" if path else key
                if isinstance(value, dict):
                    check_mutually_exclusive_fields(value, current_path)
                elif isinstance(value, list):
                    for i, item in enumerate(value):
                        if isinstance(item, dict):
                            check_mutually_exclusive_fields(item, f"{current_path}[{i}]")
        
        # 检查互斥字段
        check_mutually_exclusive_fields(result)
        
        is_valid = len(errors) == 0
        
        return {
            "is_valid": is_valid,
            "errors": errors,
            "warnings": warnings
        }
    
    def _has_non_empty_value(self, obj: Any) -> bool:
        """检查对象是否有非空值"""
        if isinstance(obj, dict):
            return any(self._has_non_empty_value(v) for v in obj.values())
        elif isinstance(obj, list):
            return len(obj) > 0 and any(self._has_non_empty_value(item) for item in obj)
        elif isinstance(obj, str):
            return bool(obj.strip())
        elif isinstance(obj, bool):
            return obj
        else:
            return obj is not None

