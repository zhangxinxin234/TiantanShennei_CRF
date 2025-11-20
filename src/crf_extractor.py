"""
主流程整合模块
整合所有模块，实现端到端的CRF自动抽取流程
"""

import argparse
import json
from pathlib import Path
from typing import Optional

from utils.llm_client import LLMClient
from utils.schema_parser import SchemaParser
from utils.data_loader import DataLoader
from field_routing import FieldRouter
from field_extraction import FieldExtractor
from result_merger import ResultMerger


class CRFExtractor:
    """CRF自动抽取器"""
    
    def __init__(
        self,
        llm_host: str = "116.115.69.238",
        llm_port: int = 7944,
        llm_model: str = "qwen3-30B-A3B"
    ):
        """
        初始化CRF抽取器
        
        Args:
            llm_host: LLM服务主机地址
            llm_port: LLM服务端口
            llm_model: LLM模型名称
        """
        # 初始化各模块
        self.llm_client = LLMClient(host=llm_host, port=llm_port, model=llm_model)
        self.schema_parser = SchemaParser()
        self.data_loader = DataLoader()
        
        self.router = FieldRouter(
            llm_client=self.llm_client,
            schema_parser=self.schema_parser,
            data_loader=self.data_loader
        )
        
        self.extractor = FieldExtractor(
            llm_client=self.llm_client,
            schema_parser=self.schema_parser,
            data_loader=self.data_loader
        )
        
        self.merger = ResultMerger(
            schema_parser=self.schema_parser,
            data_loader=self.data_loader
        )
    
    def extract_patient_crf(
        self,
        patient_name: str,
        skip_routing: bool = False,
        skip_extraction: bool = False,
        save_intermediate: bool = True
    ) -> dict:
        """
        提取患者的完整CRF
        
        Args:
            patient_name: 患者名称
            skip_routing: 是否跳过路由（使用已有路由结果）
            skip_extraction: 是否跳过抽取（使用已有抽取结果）
            save_intermediate: 是否保存中间结果
            
        Returns:
            dict: 包含CRF数据和统计信息
        """
