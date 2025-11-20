# -*- coding: utf-8 -*-
"""
CRF数据格式化工具
提供将CRF数据格式化为HTML的工具函数
"""
from typing import Any, Dict


def format_crf_html(crf_data: Dict[str, Any]) -> str:
    """
    将CRF数据格式化为HTML
    
    Args:
        crf_data: CRF数据字典
        
    Returns:
        str: HTML内容
    """
    if not crf_data:
        return "<div style='text-align: center; padding: 50px; color: #999;'>暂无数据</div>"
    
    html_parts = ["<div class='crf-container'>"]
    
    for category, content in crf_data.items():
        if not content:
            continue
        
        html_parts.append(f"<div class='category-section'>")
        html_parts.append(f"<h2 class='category-title'>{category}</h2>")
        html_parts.append(format_category_content(content))
        html_parts.append("</div>")
    
    html_parts.append("</div>")
    return "".join(html_parts)


def format_category_content(content: Any, indent: int = 0) -> str:
    """
    递归格式化分类内容
    
    Args:
        content: 内容（可以是dict、list或基本类型）
        indent: 缩进级别
        
    Returns:
        str: HTML内容
    """
    if content is None:
        return ""
    
    if isinstance(content, dict):
        html_parts = ["<div class='content-dict'>"]
        for key, value in content.items():
            html_parts.append(f"<div class='field-item' style='margin-left: {indent * 20}px;'>")
            html_parts.append(f"<span class='field-key'><strong>{key}:</strong></span>")
            html_parts.append("<span class='field-value'>")
            html_parts.append(format_category_content(value, indent + 1))
            html_parts.append("</span>")
            html_parts.append("</div>")
        html_parts.append("</div>")
        return "".join(html_parts)
    
    elif isinstance(content, list):
        html_parts = ["<ul class='content-list'>"]
        for item in content:
            html_parts.append("<li>")
            html_parts.append(format_category_content(item, indent))
            html_parts.append("</li>")
        html_parts.append("</ul>")
        return "".join(html_parts)
    
    else:
        # 基本类型
        value_str = str(content) if content is not None else ""
        if value_str:
            return f"<span>{value_str}</span>"
        return "<span class='empty-value'>(空)</span>"


def format_category_html(category: str, crf_data: Dict[str, Any]) -> str:
    """
    格式化单个分类的HTML
    
    Args:
        category: 分类名称
        crf_data: CRF数据
        
    Returns:
        str: HTML内容
    """
    if category not in crf_data:
        return "<div style='text-align: center; padding: 50px; color: #999;'>该分类暂无数据</div>"
    
    content = crf_data[category]
    html_parts = [f"<div class='category-section'>"]
    html_parts.append(f"<h2 class='category-title'>{category}</h2>")
    html_parts.append(format_category_content(content))
    html_parts.append("</div>")
    
    return "".join(html_parts)

