"""
结果合并模块
合并所有图片的抽取结果，生成完整的CRF JSON
"""

import json
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
from copy import deepcopy
from datetime import datetime

from utils.schema_parser import SchemaParser
from utils.data_loader import DataLoader


class ResultMerger:
    """结果合并器"""
    
    def __init__(
        self,
        schema_parser: SchemaParser = None,
        data_loader: DataLoader = None
    ):
        """
        初始化结果合并器
        
        Args:
            schema_parser: Schema解析器实例
            data_loader: 数据加载器实例
        """
        self.schema_parser = schema_parser or SchemaParser()
        self.data_loader = data_loader or DataLoader()
    
    def _parse_category_key(self, category_key: str) -> Tuple[str, str]:
        """
        解析 category_key，支持 "大类>子类" 或 "大类-子类" 格式
        """
        if ">" in category_key:
            parts = [p.strip() for p in category_key.split(">", 1)]
        elif "-" in category_key:
            parts = [p.strip() for p in category_key.split("-", 1)]
        else:
            parts = [category_key.strip()]
        
        category = parts[0]
        subcategory = parts[1] if len(parts) > 1 else category
        return category, subcategory
    
    def _build_extracted_payload(self, category: str, subcategory: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据子类信息构建可用于_merge_dict的payload
        """
        if subcategory and subcategory != category:
            # 如果字段结果已经包含子类名称（LLM按照schema输出）
            if isinstance(fields, dict) and subcategory in fields:
                return fields
            return {subcategory: fields}
        return fields
    
    def _init_crf_structure(self) -> Dict[str, Any]:
        """
        初始化CRF结构（使用schema的默认值）
        
        Returns:
            Dict: 初始化的CRF结构
        """
        return deepcopy(self.schema_parser.schema)
    
    def _merge_dict(self, target: Dict, source: Dict, path: str = "") -> Dict:
        """
        递归合并两个字典
        
        Args:
            target: 目标字典（会被修改）
            source: 源字典
            path: 当前路径（用于调试）
            
        Returns:
            Dict: 合并后的字典
        """
        for key, value in source.items():
            if key not in target:
                target[key] = value
            elif isinstance(value, dict) and isinstance(target[key], dict):
                # 递归合并嵌套字典
                self._merge_dict(target[key], value, f"{path}.{key}")
            elif isinstance(value, bool) and isinstance(target[key], bool):
                if key == "无":
                    # “无”为 true 代表没有信息，只要有一次明确的 false，就保持 false
                    if target[key] and not value:
                        target[key] = False
                    elif not target[key] and value:
                        # 已经为 false，保持 false
                        continue
                    else:
                        target[key] = value
                else:
                    # 普通布尔字段：只要出现 true 就保持 true
                    if value:
                        target[key] = True
            elif isinstance(value, list) and isinstance(target[key], list):
                # 合并列表（去重）
                for item in value:
                    if item not in target[key]:
                        target[key].append(item)
            else:
                # 优先使用非空值
                if value and not target[key]:
                    target[key] = value
                elif value and target[key] and value != target[key]:
                    # 值冲突，保留第一个非空值（可以根据需要改进冲突解决策略）
                    pass
        
        return target
    
    def _should_replace_value(
        self,
        old_value: Any,
        new_value: Any,
        field_path: str
    ) -> bool:
        """
        判断是否应该替换旧值
        
        Args:
            old_value: 旧值
            new_value: 新值
            field_path: 字段路径
            
        Returns:
            bool: 是否应该替换
        """
        # 如果旧值为空，替换
        if not old_value:
            return True
        
        # 如果新值为空，不替换
        if not new_value:
            return False
        
        # 对于日期字段，保留最早的日期
        if "日期" in field_path or "时间" in field_path:
            try:
                # 简单比较，实际可以用datetime解析
                return new_value < old_value
            except:
                return False
        
        # 对于数值字段，可以取平均或最新值（这里保留第一个）
        if isinstance(old_value, (int, float)) and isinstance(new_value, (int, float)):
            return False
        
        # 默认不替换
        return False
    
    def merge_extraction_results(
        self,
        extraction_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        合并抽取结果
        
        Args:
            extraction_results: 字段抽取结果
                格式: {category_name: [result_items]}
                
        Returns:
            Dict: 合并后的完整CRF JSON
        """
        # 初始化CRF结构
        merged_crf = self._init_crf_structure()
        
        # 记录合并统计
        merge_stats = {
            "total_images": 0,
            "categories_processed": [],
            "merge_conflicts": []
        }
        
        # 遍历所有分类的结果
        for category_name, result_items in extraction_results.items():
            merge_stats["categories_processed"].append(category_name)
            
            for result_item in result_items:
                merge_stats["total_images"] += 1
                
                category = result_item["category"]
                extracted_fields = result_item["extracted_fields"]
                
                # 合并到对应的CRF分类中
                if category in merged_crf:
                    self._merge_dict(
                        merged_crf[category],
                        extracted_fields,
                        path=category
                    )
        
        return merged_crf, merge_stats
    
    def merge_results(
        self,
        extraction_entries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        合并Web UI增量抽取的结果列表
        
        Args:
            extraction_entries: [{ "分类key": {字段...} }, ...]
            
        Returns:
            Dict: 合并后的CRF结构
        """
        merged_crf = self._init_crf_structure()
        
        for entry in extraction_entries:
            for category_key, fields in entry.items():
                category, subcategory = self._parse_category_key(category_key)
                
                if category not in merged_crf:
                    continue
                
                payload = self._build_extracted_payload(category, subcategory, fields)
                
                if isinstance(payload, dict):
                    self._merge_dict(merged_crf[category], payload, path=category)
        
        return merged_crf
    
    def merge_from_categorized_data(
        self,
        patient_name: str
    ) -> Dict[str, Any]:
        """
        从分类数据目录合并结果
        
        Args:
            patient_name: 患者名称
            
        Returns:
            Dict: 合并后的CRF
        """
        categorized_base = self.data_loader.base_dir / "datasets" / "categorized" / patient_name
        
        if not categorized_base.exists():
            print(f"错误: 未找到患者 {patient_name} 的分类数据")
            return {}
        
        # 收集所有抽取结果
        extraction_results = {}
        
        for category_dir in categorized_base.iterdir():
            if not category_dir.is_dir():
                continue
            
            category_name = category_dir.name
            category_results = []
            
            # 加载所有抽取结果
            extracted_files = list(category_dir.glob("*_extracted.json"))
            
            for extracted_file in extracted_files:
                with open(extracted_file, 'r', encoding='utf-8') as f:
                    result_item = json.load(f)
                    category_results.append(result_item)
            
            if category_results:
                extraction_results[category_name] = category_results
        
        # 合并结果
        merged_crf, merge_stats = self.merge_extraction_results(extraction_results)
        
        return merged_crf, merge_stats
    
    def validate_crf(self, crf: Dict[str, Any]) -> Dict[str, Any]:
        """
        验证CRF完整性
        
        Args:
            crf: CRF数据
            
        Returns:
            Dict: 验证结果
            {
                'is_valid': bool,
                'missing_required_fields': [],
                'empty_categories': [],
                'completeness': float
            }
        """
        validation_result = {
            'is_valid': True,
            'missing_required_fields': [],
            'empty_categories': [],
            'completeness': 0.0,
            'field_stats': {}
        }
        
        # 检查每个一级分类
        total_categories = len(self.schema_parser.get_all_categories())
        filled_categories = 0
        
        for category in self.schema_parser.get_all_categories():
            if category in crf and crf[category]:
                # 检查该分类是否有有效数据
                if self._has_valid_data(crf[category]):
                    filled_categories += 1
                else:
                    validation_result['empty_categories'].append(category)
            else:
                validation_result['empty_categories'].append(category)
        
        # 计算完整度
        validation_result['completeness'] = filled_categories / total_categories if total_categories > 0 else 0.0
        validation_result['filled_categories'] = filled_categories
        validation_result['total_categories'] = total_categories
        
        # 检查必填字段（根据实际需求定义）
        required_fields = [
            "一般信息.住院号",
            "填表日期及填表人.首次登记日期",
            "诊断"
        ]
        
        for field_path in required_fields:
            if not self._check_field_exists(crf, field_path):
                validation_result['missing_required_fields'].append(field_path)
                validation_result['is_valid'] = False
        
        return validation_result
    
    def _has_valid_data(self, obj: Any) -> bool:
        """
        检查对象是否包含有效数据
        
        Args:
            obj: 要检查的对象
            
        Returns:
            bool: 是否包含有效数据
        """
        if obj is None:
            return False
        
        if isinstance(obj, str):
            return bool(obj.strip())
        
        if isinstance(obj, bool):
            return True  # boolean值视为有效
        
        if isinstance(obj, (int, float)):
            return True
        
        if isinstance(obj, dict):
            return any(self._has_valid_data(v) for v in obj.values())
        
        if isinstance(obj, list):
            return len(obj) > 0 and any(self._has_valid_data(item) for item in obj)
        
        return False
    
    def _check_field_exists(self, crf: Dict, field_path: str) -> bool:
        """
        检查字段是否存在且有值
        
        Args:
            crf: CRF数据
            field_path: 字段路径（点分隔）
            
        Returns:
            bool: 字段是否存在且有值
        """
        parts = field_path.split('.')
        current = crf
        
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return False
        
        return self._has_valid_data(current)
    
    def save_result(
        self,
        crf_data: Dict[str, Any],
        patient_name: str,
        filename: str = "CRF_current.json"
    ) -> Path:
        """
        保存中间结果，供Web UI调用
        """
        output_dir = self.data_loader.base_dir / "datasets" / "results" / patient_name
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / filename
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(crf_data, f, ensure_ascii=False, indent=2)
        return output_file
    
    def validate_result(self, crf_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Web UI使用的校验别名
        """
        return self.validate_crf(crf_data)
    
    def generate_merge_report(
        self,
        patient_name: str,
        merge_stats: Dict,
        validation_result: Dict,
        output_path: str = None
    ) -> str:
        """
        生成合并报告
        
        Args:
            patient_name: 患者名称
            merge_stats: 合并统计
            validation_result: 验证结果
            output_path: 输出路径
            
        Returns:
            str: 报告内容
        """
        report_lines = [
            f"# CRF合并报告 - {patient_name}",
            f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "\n## 合并统计",
            f"- 处理图片总数: {merge_stats.get('total_images', 0)}",
            f"- 处理分类数: {len(merge_stats.get('categories_processed', []))}",
            f"- 分类列表: {', '.join(merge_stats.get('categories_processed', []))}",
            "\n## 验证结果",
            f"- 完整度: {validation_result['completeness']:.1%}",
            f"- 有效性: {'通过' if validation_result['is_valid'] else '未通过'}",
        ]
        
        if validation_result['empty_categories']:
            report_lines.append(f"\n### 空分类 ({len(validation_result['empty_categories'])}个)")
            for cat in validation_result['empty_categories']:
                report_lines.append(f"- {cat}")
        
        if validation_result['missing_required_fields']:
            report_lines.append(f"\n### 缺失必填字段 ({len(validation_result['missing_required_fields'])}个)")
            for field in validation_result['missing_required_fields']:
                report_lines.append(f"- {field}")
        
        report_content = "\n".join(report_lines)
        
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_content)
            print(f"\n合并报告已保存: {output_path}")
        
        return report_content
    
    def save_crf(
        self,
        patient_name: str,
        crf: Dict[str, Any],
        output_dir: str = None
    ) -> Path:
        """
        保存CRF JSON文件
        
        Args:
            patient_name: 患者名称
            crf: CRF数据
            output_dir: 输出目录（可选）
            
        Returns:
            Path: 保存的文件路径
        """
        if output_dir is None:
            output_dir = self.data_loader.base_dir / "datasets" / "results" / patient_name
        else:
            output_dir = Path(output_dir)
        
        output_dir.mkdir(parents=True, exist_ok=True)
        
        output_file = output_dir / "CRF.json"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(crf, f, ensure_ascii=False, indent=2)
        
        print(f"\nCRF已保存: {output_file}")
        
        return output_file


def main():
    """主函数，用于测试"""
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python result_merger.py <患者名称>")
        print("示例: python result_merger.py 汪国义LGI1111")
        return
    
    patient_name = sys.argv[1]
    
    # 创建合并器
    merger = ResultMerger()
    
    # 合并结果
    print(f"开始合并患者 {patient_name} 的CRF数据...")
    merged_crf, merge_stats = merger.merge_from_categorized_data(patient_name)
    
    # 验证
    validation_result = merger.validate_crf(merged_crf)
    
    # 保存CRF
    crf_file = merger.save_crf(patient_name, merged_crf)
    
    # 生成报告
    report_path = crf_file.parent / "merge_report.md"
    merger.generate_merge_report(patient_name, merge_stats, validation_result, str(report_path))
    
    print(f"\n✓ 合并完成！")
    print(f"  - CRF文件: {crf_file}")
    print(f"  - 完整度: {validation_result['completeness']:.1%}")
    print(f"  - 空分类: {len(validation_result['empty_categories'])}个")


if __name__ == "__main__":
    main()

