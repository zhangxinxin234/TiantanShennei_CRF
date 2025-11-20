"""
数据加载工具模块
用于加载OCR结果、VLM结果和合并同一患者的多张图片数据
"""

import os
import json
from typing import Dict, List, Optional, Tuple
from pathlib import Path


class DataLoader:
    """数据加载器类"""
    
    def __init__(self, base_dir: str = None):
        """
        初始化数据加载器
        
        Args:
            base_dir: 项目根目录，默认为None时自动推断
        """
        if base_dir is None:
            # 自动推断项目根目录（假设此文件在src/utils/下）
            current_file = Path(__file__).resolve()
            self.base_dir = current_file.parent.parent.parent
        else:
            self.base_dir = Path(base_dir)
        
        self.raw_dir = self.base_dir / "datasets" / "raw"
        self.ocr_dir = self.base_dir / "datasets" / "ocr"
        self.vlm_dir = self.base_dir / "datasets" / "vlm"
    
    def load_ocr_result(self, patient_name: str, image_num: str) -> Optional[str]:
        """
        加载OCR结果
        
        Args:
            patient_name: 患者名称（如"汪国义LGI1111"）
            image_num: 图片编号（如"1"）
            
        Returns:
            str: OCR文本内容，如果文件不存在返回None
        """
        ocr_file = self.ocr_dir / patient_name / f"{image_num}.txt" / "result.mmd"
        
        if not ocr_file.exists():
            return None
        
        try:
            with open(ocr_file, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            print(f"读取OCR文件失败 {ocr_file}: {e}")
            return None
    
    def load_vlm_result(self, patient_name: str, image_num: str) -> Optional[str]:
        """
        加载VLM结果
        
        Args:
            patient_name: 患者名称（如"汪国义LGI1111"）
            image_num: 图片编号（如"1"）
            
        Returns:
            str: VLM文本内容，如果文件不存在返回None
        """
        vlm_file = self.vlm_dir / patient_name / f"{image_num}.json"
        
        if not vlm_file.exists():
            return None
        
        try:
            with open(vlm_file, 'r', encoding='utf-8') as f:
                content = f.read()
                # JSON文件内容是字符串化的JSON，需要两次解析
                json_str = json.loads(content)
                vlm_data = json.loads(json_str)
                
                # 将JSON中的所有值合并成文本
                if isinstance(vlm_data, dict):
                    # 合并所有值，用换行符分隔
                    text_parts = []
                    for key, value in vlm_data.items():
                        if value:
                            text_parts.append(str(value))
                    return '\n\n'.join(text_parts)
                else:
                    # 如果不是字典，直接转换为字符串
                    return str(vlm_data)
        except Exception as e:
            print(f"读取VLM文件失败 {vlm_file}: {e}")
            return None
    
    def get_raw_image_path(self, patient_name: str, image_num: str) -> Optional[Path]:
        """
        获取原始图片路径
        
        Args:
            patient_name: 患者名称
            image_num: 图片编号
            
        Returns:
            Path: 图片路径，如果不存在返回None
        """
        image_file = self.raw_dir / patient_name / f"{image_num}.jpg"
        
        if image_file.exists():
            return image_file
        
        return None
    
    def load_patient_data(self, patient_name: str, image_num: str) -> Dict[str, any]:
        """
        加载单张图片的所有相关数据
        
        Args:
            patient_name: 患者名称
            image_num: 图片编号
            
        Returns:
            Dict: 包含所有数据的字典
            {
                'patient_name': str,
                'image_num': str,
                'ocr_text': str,
                'vlm_text': str,
                'image_path': Path
            }
        """
        return {
            'patient_name': patient_name,
            'image_num': image_num,
            'ocr_text': self.load_ocr_result(patient_name, image_num),
            'vlm_text': self.load_vlm_result(patient_name, image_num),
            'image_path': self.get_raw_image_path(patient_name, image_num)
        }
    
    def list_patient_images(self, patient_name: str) -> List[str]:
        """
        列出患者的所有图片编号
        
        Args:
            patient_name: 患者名称
            
        Returns:
            List[str]: 图片编号列表，按数字排序
        """
        patient_raw_dir = self.raw_dir / patient_name
        
        if not patient_raw_dir.exists():
            return []
        
        image_files = list(patient_raw_dir.glob("*.jpg"))
        image_nums = [f.stem for f in image_files]
        
        # 按数字排序
        try:
            image_nums.sort(key=lambda x: int(x))
        except ValueError:
            # 如果有非数字编号，则按字符串排序
            image_nums.sort()
        
        return image_nums

    def get_patient_images(self, patient_name: str) -> List[str]:
        """
        兼容旧接口：获取患者所有图片编号

        Args:
            patient_name: 患者名称

        Returns:
            List[str]: 图片编号列表
        """
        return self.list_patient_images(patient_name)
    
    def load_all_patient_data(self, patient_name: str) -> List[Dict[str, any]]:
        """
        加载患者的所有图片数据
        
        Args:
            patient_name: 患者名称
            
        Returns:
            List[Dict]: 所有图片数据的列表
        """
        image_nums = self.list_patient_images(patient_name)
        return [self.load_patient_data(patient_name, num) for num in image_nums]
    
    def get_all_patients(self) -> List[str]:
        """
        列出所有患者名称

        Returns:
            List[str]: 患者名称列表
        """
        if not self.raw_dir.exists():
            return []

        patient_dirs = [d.name for d in self.raw_dir.iterdir() if d.is_dir()]
        return sorted(patient_dirs)
    
    def get_ocr_image_path(self, patient_name: str, image_num: str) -> Optional[Path]:
        """
        获取OCR结果中的标注图片路径
        
        Args:
            patient_name: 患者名称
            image_num: 图片编号
            
        Returns:
            Path: OCR标注图片路径，如果不存在返回None
        """
        ocr_image = self.ocr_dir / patient_name / f"{image_num}.txt" / "result_with_boxes.jpg"
        
        if ocr_image.exists():
            return ocr_image
        
        return None
    
    def validate_data_completeness(self, patient_name: str, image_num: str) -> Dict[str, bool]:
        """
        验证数据完整性
        
        Args:
            patient_name: 患者名称
            image_num: 图片编号
            
        Returns:
            Dict: 数据完整性检查结果
            {
                'has_raw_image': bool,
                'has_ocr': bool,
                'has_vlm': bool,
                'is_complete': bool
            }
        """
        result = {
            'has_raw_image': self.get_raw_image_path(patient_name, image_num) is not None,
            'has_ocr': self.load_ocr_result(patient_name, image_num) is not None,
            'has_vlm': self.load_vlm_result(patient_name, image_num) is not None
        }
        result['is_complete'] = all(result.values())
        
        return result

