"""
字段路由模块
判断每张图片属于CRF的哪个部分，支持细粒度分类
"""

import json
from typing import Dict, List, Tuple, Optional, Any
from pathlib import Path
import shutil

from utils.llm_client import LLMClient
from utils.schema_parser import SchemaParser
from utils.data_loader import DataLoader


class FieldRouter:
    """字段路由器"""

    def __init__(
        self,
        llm_client: LLMClient = None,
        schema_parser: SchemaParser = None,
        data_loader: DataLoader = None,
        confidence_threshold: float = 0.6
    ):
        """
        初始化字段路由器

        Args:
            llm_client: LLM客户端实例
            schema_parser: Schema解析器实例
            data_loader: 数据加载器实例
            confidence_threshold: 置信度阈值
        """
        self.llm_client = llm_client or LLMClient()
        self.schema_parser = schema_parser or SchemaParser()
        self.data_loader = data_loader or DataLoader()
        self.confidence_threshold = confidence_threshold

        # 获取分类和关键词
        self.keywords_map = self.schema_parser.get_subcategory_keywords()
        self.valid_class_pairs = set(self.schema_parser.get_all_subcategories_flat())

    def _normalize_classification_entry(self, entry: Any) -> Tuple[str, str]:
        """
        解析LLM返回的分类条目，兼容多种格式
        处理重复的子分类名称（如"诊断 > 入院诊断 > 入院诊断"）
        """
        category = None
        subcategory = None

        if isinstance(entry, dict):
            category = entry.get("category") or entry.get("大类")
            subcategory = entry.get("subcategory") or entry.get("子类") or category
        elif isinstance(entry, str):
            if ">" in entry:
                # 处理多个">"的情况，只取前两部分
                parts = [p.strip() for p in entry.split(">")]
                if len(parts) >= 2:
                    category = parts[0]
                    subcategory = parts[1]
                    # 如果subcategory中还包含">"，说明有重复（如"入院诊断 > 入院诊断"）
                    if ">" in subcategory:
                        # 只取第一部分
                        subcategory = subcategory.split(">")[0].strip()
                    # 如果subcategory等于category，说明是简单分类
                    if subcategory == category:
                        pass  # 保持原样
                else:
                    category = subcategory = parts[0] if parts else entry.strip()
            elif "-" in entry:
                parts = [p.strip() for p in entry.split("-", 1)]
                category, subcategory = parts[0], parts[1] if len(parts) > 1 else parts[0]
            else:
                category = subcategory = entry.strip()
        else:
            raise ValueError(f"无法解析的分类条目: {entry}")

        if not category:
            raise ValueError("分类category不能为空")
        if not subcategory:
            subcategory = category

        # 验证并修复：如果subcategory在valid_class_pairs中不存在，尝试修复
        # 例如："诊断 > 入院诊断 > 入院诊断" -> "诊断 > 入院诊断"
        if (category, subcategory) not in self.valid_class_pairs:
            # 尝试查找匹配的子分类
            possible_subcats = [sc for cat, sc in self.valid_class_pairs if cat == category]
            if possible_subcats:
                # 如果subcategory包含在某个可能的子分类中，使用那个子分类
                for possible_subcat in possible_subcats:
                    if possible_subcat in subcategory or subcategory in possible_subcat:
                        subcategory = possible_subcat
                        break
                # 如果还是找不到，尝试精确匹配（去除空格和特殊字符）
                if (category, subcategory) not in self.valid_class_pairs:
                    for possible_subcat in possible_subcats:
                        if possible_subcat.replace(" ", "").replace("-", "") == subcategory.replace(" ", "").replace("-", ""):
                            subcategory = possible_subcat
                            break
                # 如果还是找不到，使用category作为subcategory（简单分类）
                if (category, subcategory) not in self.valid_class_pairs:
                    subcategory = category

        return category, subcategory

    def _build_routing_prompt(self, ocr_text: str, vlm_text: str) -> str:
        """
        构建路由提示词

        Args:
            ocr_text: OCR识别的文本
            vlm_text: VLM提取的文本

        Returns:
            str: 构建的提示词
        """
        # 获取所有分类
        all_categories = self.schema_parser.get_all_subcategories_flat()

        # 构建分类列表说明
        categories_desc = []
        for i, (main_cat, sub_cat) in enumerate(all_categories, 1):
            keywords = self.keywords_map.get((main_cat, sub_cat), [])
            keywords_str = "、".join(keywords[:10]) if keywords else ""

            # 获取该分类的字段说明
            field_description = self.schema_parser.get_category_field_descriptions(main_cat, sub_cat)

            if main_cat == sub_cat:
                # 简单分类
                categories_desc.append(
                    f"{i}. {main_cat}\n   说明: {field_description}\n   关键词: {keywords_str}"
                )
            else:
                # 细分类
                categories_desc.append(
                    f"{i}. {main_cat} > {sub_cat}\n   说明: {field_description}\n   关键词: {keywords_str}"
                )

        categories_text = "\n".join(categories_desc)

        prompt = f"""你是一个医疗病历分类专家。请根据图片经 OCR 和 VLM 提取出的内容，判断该图片内容属于 CRF（病例报告表）中的哪些部分（可多选）。

## 可选分类列表：
{categories_text}

## VLM提取内容：
{vlm_text[:3000] if vlm_text else "无"}

---

## 分类任务要求（必须严格遵守）
1. **必须从上述分类列表中选择 VLM 文本所涉及到的所有分类，可多选。**
2. **不得使用列表外的分类，不得创造新分类，不得修改分类名称。**
3. 如果内容不属于任何 CRF 分类，则返回空数组：`{{"classifications": []}}`.
4. **最多选择 10 个分类**（若超过，则选最核心的 10 个）。

## 输出格式（JSON）：
{{
  "classifications": [
    {{
      "category": "大类名称",
      "subcategory": "子类名称"
    }}
  ]
}}

请直接输出JSON，不要添加其他说明文字。必须输出所有涉及到的分类，不要遗漏。"""

        return prompt

    def route_image(self, patient_name: str, image_num: str, ocr_text: str = None, vlm_text: str = None) -> List[Dict]:
        """
        对单张图片进行路由分类

        Args:
            patient_name: 患者名称
            image_num: 图片编号
            ocr_text: OCR文本（如果为None则自动加载）
            vlm_text: VLM文本（如果为None则自动加载）

        Returns:
            List[Dict]: 分类结果列表（所有涉及到的分类）
            [
                {
                    'category': '大类',
                    'subcategory': '子类'
                }
            ]
        """
        # 加载数据（如果未提供）
        if ocr_text is None:
            ocr_text = self.data_loader.load_ocr_result(patient_name, image_num)
        if vlm_text is None:
            vlm_text = self.data_loader.load_vlm_result(patient_name, image_num)

        if not ocr_text and not vlm_text:
            print(f"警告: 图片 {patient_name}/{image_num} 没有可用的OCR或VLM文本")
            return []

        # 构建提示词
        prompt = self._build_routing_prompt(ocr_text or "", vlm_text or "")

        # 调用LLM
        system_prompt = "你是一个专业的医疗病历分类助手，擅长根据病历内容进行精确、多标签分类。你必须严格从给定的分类列表中选择，并且必须 输出所有涉及到的分类，不得遗漏，也不得创造新分类。如果图片内容完全不属于任何 CRF 分类，则返回空数组：{“classifications”: []}"

        try:
            response_json = self.llm_client.generate_json(
                prompt,
                system=system_prompt,
                temperature=0.1,
                verbose=False
            )

            if not response_json or "classifications" not in response_json:
                print(f"警告: 无法解析路由结果 {patient_name}/{image_num}")
                return []

            classifications = response_json["classifications"]
            if not isinstance(classifications, list):
                classifications = [classifications]

            # 如果返回空列表，说明图片不涉及任何分类信息，跳过该图片
            if len(classifications) == 0:
                print(f"信息: 图片 {patient_name}/{image_num} 不涉及任何CRF分类信息，跳过该图片")
                return []

            # 检查分类数量（一张图片最多不会超过10个分类）
            max_classifications = 10
            if len(classifications) > max_classifications:
                print(f"警告: 图片 {patient_name}/{image_num} 返回了 {len(classifications)} 个分类，超过限制 {max_classifications}，只处理前 {max_classifications} 个")

            # 验证分类是否在schema中
            valid_classifications = []
            seen_pairs = set()  # 用于去重

            # 最多处理10个分类
            for entry in classifications[:max_classifications]:
                try:
                    category, subcategory = self._normalize_classification_entry(entry)
                except ValueError as e:
                    print(f"警告: {e}")
                    continue

                # 去重：避免重复的分类
                pair = (category, subcategory)
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)

                # 验证分类：首先检查精确匹配，如果不是，检查分类是否存在
                is_valid = False
                if (category, subcategory) in self.valid_class_pairs:
                    # 精确匹配
                    is_valid = True
                elif category in self.schema_parser.field_categories:
                    # 分类存在，接受该分类对（放宽验证，允许更深层的子分类）
                    is_valid = True
                    # 如果subcategory不在已知子分类中，尝试规范化
                    if (category, subcategory) not in self.valid_class_pairs:
                        # 尝试查找最匹配的子分类
                        possible_subcats = [sc for cat, sc in self.valid_class_pairs if cat == category]
                        if possible_subcats:
                            # 如果subcategory包含在某个可能的子分类中，或反之，使用那个子分类
                            matched = False
                            for possible_subcat in possible_subcats:
                                if possible_subcat in subcategory or subcategory in possible_subcat:
                                    subcategory = possible_subcat
                                    matched = True
                                    break
                            # 如果还是找不到，保持原样（接受LLM返回的子分类）

                if is_valid:
                    valid_classifications.append({
                        'category': category,
                        'subcategory': subcategory
                    })
                else:
                    print(f"警告: 忽略无效分类 {category} > {subcategory}")

            # 如果最终没有有效分类，说明图片不涉及任何分类信息，跳过该图片
            if not valid_classifications:
                print(f"信息: 图片 {patient_name}/{image_num} 没有有效的分类信息，跳过该图片")
                return []

            return valid_classifications

        except Exception as e:
            print(f"路由过程出错 {patient_name}/{image_num}: {e}")
            return []

    def organize_files_by_category(
        self,
        patient_name: str,
        image_num: str,
        classifications: List[Dict],
        copy_files: bool = True
    ) -> List[Path]:
        """
        根据分类结果组织文件（一张图片可以对应多个分类）

        Args:
            patient_name: 患者名称
            image_num: 图片编号
            classifications: 分类结果列表
            copy_files: 是否复制文件（False则只返回目标路径）

        Returns:
            List[Path]: 创建的目录路径列表
        """
        created_dirs = []

        if not classifications:
            return created_dirs

        # 获取源文件路径
        raw_image = self.data_loader.get_raw_image_path(patient_name, image_num)
        ocr_dir = self.data_loader.ocr_dir / patient_name / f"{image_num}.txt"
        vlm_file = self.data_loader.vlm_dir / patient_name / f"{image_num}.json"

        # 为每个分类创建目录并复制文件
        for classification in classifications:
            category = classification["category"]
            subcategory = classification["subcategory"]

            # 构建目标目录路径
            if category == subcategory:
                # 简单分类，不需要子目录
                category_dir_name = category
            else:
                # 细分类，使用"大类-子类"格式
                category_dir_name = f"{category}-{subcategory}"

            target_base = self.data_loader.base_dir / "datasets" / "categorized" / patient_name / category_dir_name

            if copy_files:
                # 创建目标目录
                target_base.mkdir(parents=True, exist_ok=True)
                created_dirs.append(target_base)

                # 复制原始图片
                if raw_image and raw_image.exists():
                    target_image = target_base / f"{image_num}.jpg"
                    shutil.copy2(raw_image, target_image)
                    print(f"  复制图片: {target_image}")

                # 复制OCR结果
                if ocr_dir.exists():
                    target_ocr_dir = target_base / f"{image_num}_ocr"
                    if target_ocr_dir.exists():
                        shutil.rmtree(target_ocr_dir)
                    shutil.copytree(ocr_dir, target_ocr_dir)
                    print(f"  复制OCR: {target_ocr_dir}")

                # 复制VLM结果
                if vlm_file.exists():
                    target_vlm = target_base / f"{image_num}_vlm.json"
                    shutil.copy2(vlm_file, target_vlm)
                    print(f"  复制VLM: {target_vlm}")

                # 保存分类元数据（只保留必要字段）
                metadata = {
                    "patient_name": patient_name,
                    "image_num": image_num,
                    "all_classifications": classifications
                }

                metadata_file = target_base / f"{image_num}_metadata.json"
                with open(metadata_file, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, ensure_ascii=False, indent=2)
                print(f"  保存元数据: {metadata_file}")

        return created_dirs

    def route_patient_all_images(
        self,
        patient_name: str,
        organize_files: bool = True
    ) -> Dict[str, List[Dict]]:
        """
        对患者的所有图片进行路由

        Args:
            patient_name: 患者名称
            organize_files: 是否组织文件

        Returns:
            Dict: {image_num: [classifications]}
        """
        image_nums = self.data_loader.list_patient_images(patient_name)
        results = {}

        print(f"\n开始路由患者 {patient_name} 的 {len(image_nums)} 张图片...")

        for i, image_num in enumerate(image_nums, 1):
            print(f"\n[{i}/{len(image_nums)}] 处理图片 {image_num}...")

            classifications = self.route_image(patient_name, image_num)
            results[image_num] = classifications

            if classifications:
                top = classifications[0]
                print(f"  分类: {top['category']} > {top['subcategory']}")

                if organize_files:
                    self.organize_files_by_category(patient_name, image_num, classifications)
            else:
                print(f"  警告: 未能分类图片 {image_num}")

        return results

