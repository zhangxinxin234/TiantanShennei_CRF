# -*- coding: utf-8 -*-
"""
Flask Web应用
提供可视化的CRF表查看和重新生成功能
"""
import json
import os
from pathlib import Path
from typing import Dict, Any, Optional
from flask import Flask, render_template, request, jsonify, Response, stream_with_context
import logging
from threading import Thread
import time

from utils.data_loader import DataLoader
from utils.schema_parser import SchemaParser
from utils.crf_formatter import format_crf_html, format_category_html
from crf_extractor import CRFExtractor
from result_merger import ResultMerger

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)

# 全局变量
data_loader = DataLoader()
schema_parser = SchemaParser()
extractor = None


def get_extractor() -> CRFExtractor:
    """获取抽取器（延迟初始化）"""
    global extractor
    if extractor is None:
        extractor = CRFExtractor()
    return extractor


@app.route('/')
def index():
    """首页"""
    patients = data_loader.get_all_patients()
    categories = schema_parser.get_all_categories()
    return render_template('index.html', patients=patients, categories=categories)


# 分类名称到英文文件名的映射
CATEGORY_NAME_MAP = {
    "填表日期及填表人": "form_date_and_filler",
    "一般信息": "general_info",
    "人口学特征": "demographics",
    "个人史": "personal_history",
    "既往史": "past_history",
    "目前口服用药情况": "current_medication",
    "家族史": "family_history",
    "本次发病临床表现": "current_onset_symptoms",
    "实验室检查": "laboratory_tests",
    "辅助检查": "auxiliary_examinations",
    "治疗后(出院前)复查": "post_treatment_review",
    "诊断": "diagnosis",
    "治疗": "treatment"
}

# 反向映射（英文文件名 -> 中文名称）
CATEGORY_FILE_MAP = {v: k for k, v in CATEGORY_NAME_MAP.items()}


@app.route('/category/<category_name>')
def category_page(category_name):
    """单个分类的独立页面"""
    patients = data_loader.get_all_patients()
    categories = schema_parser.get_all_categories()

    # 支持中文分类名和英文文件名两种方式
    # 如果是中文分类名，转换为英文文件名
    if category_name in categories:
        template_name = CATEGORY_NAME_MAP.get(category_name, category_name)
        display_name = category_name
    elif category_name in CATEGORY_FILE_MAP:
        template_name = category_name
        display_name = CATEGORY_FILE_MAP[category_name]
    else:
        return "分类不存在", 404

    # 验证分类是否存在
    if display_name not in categories:
        return "分类不存在", 404

    # 检查是否有表单显示参数
    show_form = request.args.get('form') == 'true'

    # 如果是个人史且要求显示表单，使用新的表单模板
    if display_name == '个人史' and show_form:
        template_path = 'categories/personal_history_form.html'
        try:
            return render_template(template_path)
        except Exception as e:
            logger.warning(f"加载个人史表单模板失败: {e}，使用默认模板")

    # 尝试加载该分类的独立模板，如果不存在则使用基础模板
    template_path = f'categories/{template_name}.html'
    try:
        # 检查模板文件是否存在
        template_file = Path(__file__).parent / 'templates' / template_path
        if template_file.exists():
            return render_template(template_path)
        else:
            # 如果不存在，使用基础模板
            return render_template('categories/base_category.html',
                                 category_name=display_name,
                                 patients=patients)
    except Exception as e:
        logger.warning(f"加载分类模板失败 {template_path}: {e}，使用基础模板")
        return render_template('categories/base_category.html',
                             category_name=display_name,
                             patients=patients)


@app.route('/api/patients', methods=['GET'])
def get_patients():
    """获取患者列表API"""
    patients = data_loader.get_all_patients()
    return jsonify({'patients': patients})


@app.route('/api/category_data', methods=['POST'])
def get_category_data():
    """获取单个分类的数据API"""
    data = request.get_json()
    patient = data.get('patient')
    category = data.get('category')
    return_raw = data.get('return_raw', False)  # 新增参数，控制是否返回原始数据

    if not patient:
        return jsonify({'error': '请选择患者'}), 400

    if not category:
        return jsonify({'error': '请指定分类'}), 400

    try:
        base_dir = data_loader.base_dir
        results_dir = base_dir / "datasets" / "results" / patient

        # 优先查找 CRF.json，如果不存在则查找 CRF_current.json
        crf_file = results_dir / "CRF.json"
        if not crf_file.exists():
            crf_file = results_dir / "CRF_current.json"

        if not crf_file.exists():
            return jsonify({
                'error': f'未找到患者 {patient} 的CRF结果文件。请先运行抽取流程。'
            }), 404

        with open(crf_file, 'r', encoding='utf-8') as f:
            crf_data = json.load(f)

        # 如果请求返回原始数据，直接返回JSON
        if return_raw:
            category_data = crf_data.get(category, {})
            return jsonify({
                'success': True,
                'data': category_data,
                'category': category,
                'patient': patient
            })

        # 格式化该分类的HTML
        html_content = format_category_html(category, crf_data)

        return jsonify({
            'success': True,
            'html': html_content,
            'category': category,
            'patient': patient
        })

    except Exception as e:
        logger.error(f"Error loading category data for {patient}/{category}: {e}", exc_info=True)
        return jsonify({'error': f'加载失败: {str(e)}'}), 500


@app.route('/api/load_crf', methods=['POST'])
def load_crf():
    """加载CRF数据API"""
    data = request.get_json()
    patient = data.get('patient')

    if not patient:
        return jsonify({'error': '请选择患者'}), 400

    try:
        base_dir = data_loader.base_dir
        results_dir = base_dir / "datasets" / "results" / patient

        # 优先查找 CRF.json，如果不存在则查找 CRF_current.json
        crf_file = results_dir / "CRF.json"
        if not crf_file.exists():
            crf_file = results_dir / "CRF_current.json"

        if not crf_file.exists():
            return jsonify({
                'error': f'未找到患者 {patient} 的CRF结果文件。请先运行抽取流程。'
            }), 404

        with open(crf_file, 'r', encoding='utf-8') as f:
            crf_data = json.load(f)

        # 获取验证信息
        merger = ResultMerger()
        validation = merger.validate_result(crf_data)

        # 格式化HTML
        html_content = format_crf_html(crf_data)

        # 格式化各分类的HTML
        categories = schema_parser.get_all_categories()
        category_htmls = {}
        for category in categories:
            category_htmls[category] = format_category_html(category, crf_data)

        return jsonify({
            'success': True,
            'html': html_content,
            'category_htmls': category_htmls,
            'json': crf_data,
            'validation': {
                'filled_categories': validation['filled_categories'],
                'total_categories': validation['total_categories'],
                'empty_categories': validation['empty_categories']
            },
            'status': f"已加载患者 {patient} 的CRF表\n已填写分类: {validation['filled_categories']}/{validation['total_categories']}"
        })

    except Exception as e:
        logger.error(f"Error loading CRF for {patient}: {e}", exc_info=True)
        return jsonify({'error': f'加载失败: {str(e)}'}), 500


@app.route('/api/regenerate', methods=['GET', 'POST'])
def regenerate_crf():
    """重新生成CRF API（流式响应）"""
    if request.method == 'GET':
        patient = request.args.get('patient')
    else:
        data = request.get_json()
        patient = data.get('patient') if data else None

    if not patient:
        return jsonify({'error': '请选择患者'}), 400

    def generate():
        """生成器函数，用于流式返回结果"""
        try:
            crf_extractor = get_extractor()
            data_loader_instance = crf_extractor.data_loader
            field_extractor = crf_extractor.extractor

            # 检查分类目录是否存在
            categorized_base = data_loader_instance.base_dir / "datasets" / "categorized" / patient

            if not categorized_base.exists():
                # 如果没有分类目录，先进行路由
                from field_routing import FieldRouter
                router = FieldRouter(crf_extractor.llm_client, crf_extractor.schema_parser, data_loader_instance)
                router.route_patient_all_images(patient, organize_files=True)

            # 获取所有分类目录
            category_dirs = [d for d in categorized_base.iterdir() if d.is_dir()]

            if not category_dirs:
                yield json.dumps({'error': '未找到分类数据，请先进行路由'}) + '\n'
                return

            # 初始化合并结果
            merger = ResultMerger(crf_extractor.schema_parser)
            all_extractions = []

            # 统计分类任务数（按大类/子类计算）
            total_tasks = len(category_dirs)
            completed = 0
            categories = schema_parser.get_all_categories()

            # 按分类目录遍历处理
            for cat_idx, category_dir in enumerate(category_dirs):
                category_name = category_dir.name

                # 解析大类和子类
                if "-" in category_name:
                    category, subcategory = category_name.split("-", 1)
                else:
                    category = subcategory = category_name

                cat_label = f"{category} > {subcategory}" if subcategory != category else category

                # 查找该分类下的所有图片（通过metadata文件）
                metadata_files = list(category_dir.glob("*_metadata.json"))

                if not metadata_files:
                    continue

                # 汇总同一分类下的所有OCR/VLM文本
                combined_ocr_parts = []
                combined_vlm_parts = []
                image_nums = []

                for metadata_file in metadata_files:
                    try:
                        with open(metadata_file, 'r', encoding='utf-8') as f:
                            metadata = json.load(f)

                        image_num = metadata.get("image_num")
                        if not image_num:
                            continue
                        image_nums.append(image_num)

                        ocr_dir = category_dir / f"{image_num}_ocr"
                        if ocr_dir.exists():
                            ocr_file = ocr_dir / "result.mmd"
                            if ocr_file.exists():
                                with open(ocr_file, 'r', encoding='utf-8') as f:
                                    ocr_text = f.read().strip()
                                if ocr_text:
                                    combined_ocr_parts.append(f"【图片{image_num} OCR】\n{ocr_text}")

                        vlm_file = category_dir / f"{image_num}_vlm.json"
                        if vlm_file.exists():
                            try:
                                with open(vlm_file, 'r', encoding='utf-8') as f:
                                    content = f.read()
                                    json_str = json.loads(content)
                                    vlm_data = json.loads(json_str)

                                    if isinstance(vlm_data, dict):
                                        text_parts = []
                                        for key, value in vlm_data.items():
                                            if value:
                                                text_parts.append(str(value))
                                        vlm_text = '\n\n'.join(text_parts)
                                    else:
                                        vlm_text = str(vlm_data)
                            except Exception as e:
                                logger.warning(f"读取VLM文件失败 {vlm_file}: {e}")
                                vlm_text = None
                        else:
                            vlm_text = None

                        if vlm_text:
                            combined_vlm_parts.append(f"【图片{image_num} VLM】\n{vlm_text.strip()}")

                    except Exception as e:
                        logger.error(f"Error aggregating {cat_label} image data: {e}")
                        continue

                combined_ocr_text = "\n\n".join(combined_ocr_parts).strip()
                combined_vlm_text = "\n\n".join(combined_vlm_parts).strip()

                if not combined_ocr_text and not combined_vlm_text:
                    logger.info(f"分类 {cat_label} 没有可用的OCR/VLM文本，跳过")
                    continue

                # 如果 combined_vlm_text 超过 4096，则分多次提取再合并
                if len(combined_vlm_text) > 4096:
                    logger.info(f"分类 {cat_label} VLM文本长度 {len(combined_vlm_text)}，超过4096，将分多次提取")
                    
                    # 按图片分割（因为combined_vlm_parts已经按图片组织）
                    category_fields = {}
                    temp_merger = ResultMerger(crf_extractor.schema_parser)
                    batch_count = 0
                    success_count = 0
                    fail_count = 0
                    
                    # 先计算总批次数（用于显示进度）
                    current_batch_for_count = []
                    current_length_for_count = 0
                    total_batches = 0
                    for vlm_part in combined_vlm_parts:
                        part_length = len(vlm_part)
                        separator_length = 2 if current_batch_for_count else 0
                        new_length = current_length_for_count + separator_length + part_length
                        if new_length > 4096 and current_batch_for_count:
                            total_batches += 1
                            current_batch_for_count = [vlm_part]
                            current_length_for_count = part_length
                        else:
                            current_batch_for_count.append(vlm_part)
                            current_length_for_count += separator_length + part_length
                    if current_batch_for_count:
                        total_batches += 1
                    
                    # 将 combined_vlm_parts 按 4096 字符限制分组
                    current_batch = []
                    current_length = 0
                    
                    def process_batch(batch_parts, batch_num, total_batches):
                        """处理单个批次并返回是否成功"""
                        nonlocal category_fields, success_count, fail_count
                        try:
                            batch_vlm_text = "\n\n".join(batch_parts).strip()
                            logger.info(f"分类 {cat_label} 批次 {batch_num}/{total_batches} 开始提取，VLM文本长度: {len(batch_vlm_text)}")
                            
                            # 检查批次文本是否为空
                            if not batch_vlm_text and not combined_ocr_text:
                                logger.info(f"分类 {cat_label} 批次 {batch_num} 跳过：VLM和OCR文本都为空")
                                return False
                            
                            # 使用 return_status=True 来获取状态信息
                            extraction_result = field_extractor.extract_fields(
                                category,
                                subcategory,
                                combined_ocr_text,  # OCR文本保持不变
                                batch_vlm_text,
                                return_status=True
                            )
                            
                            # 检查返回格式
                            if isinstance(extraction_result, dict) and "status" in extraction_result:
                                status = extraction_result.get("status")
                                batch_fields = extraction_result.get("result", {})
                                
                                if status == "success" and batch_fields:
                                    temp_merger._merge_dict(category_fields, batch_fields, path=category)
                                    success_count += 1
                                    field_keys = list(batch_fields.keys()) if isinstance(batch_fields, dict) else []
                                    logger.info(f"分类 {cat_label} 批次 {batch_num} 提取成功，提取到 {len(field_keys)} 个顶级字段")
                                    validation = extraction_result.get("validation")
                                    if validation and (validation.get("errors") or validation.get("warnings")):
                                        logger.warning(f"分类 {cat_label} 批次 {batch_num} 校验发现问题:")
                                        for error in validation.get("errors", []):
                                            logger.warning(f"  - 错误: {error}")
                                        for warning in validation.get("warnings", []):
                                            logger.warning(f"  - 警告: {warning}")
                                    return True
                                elif status == "skipped":
                                    # 预检查失败，这是正常的过滤行为，不算失败
                                    logger.info(f"分类 {cat_label} 批次 {batch_num} 跳过：文本中不包含相关信息（正常过滤）")
                                    return False
                                elif status == "failed":
                                    # JSON解析失败或其他提取失败
                                    fail_count += 1
                                    logger.warning(f"分类 {cat_label} 批次 {batch_num} 提取失败：JSON解析失败或返回空结果")
                                    return False
                                elif status == "error":
                                    # 异常错误
                                    fail_count += 1
                                    logger.error(f"分类 {cat_label} 批次 {batch_num} 提取出错：发生异常")
                                    return False
                                else:
                                    # 未知状态
                                    fail_count += 1
                                    logger.warning(f"分类 {cat_label} 批次 {batch_num} 提取失败：未知状态 {status}")
                                    return False
                            else:
                                # 兼容旧格式（没有状态信息）
                                batch_fields = extraction_result if extraction_result else {}
                                if batch_fields:
                                    temp_merger._merge_dict(category_fields, batch_fields, path=category)
                                    success_count += 1
                                    field_keys = list(batch_fields.keys()) if isinstance(batch_fields, dict) else []
                                    logger.info(f"分类 {cat_label} 批次 {batch_num} 提取成功，提取到 {len(field_keys)} 个顶级字段")
                                    return True
                                else:
                                    fail_count += 1
                                    logger.warning(f"分类 {cat_label} 批次 {batch_num} 提取失败：返回空结果")
                                    return False
                        except Exception as e:
                            fail_count += 1
                            logger.error(f"分类 {cat_label} 批次 {batch_num} 提取出错: {e}", exc_info=True)
                            return False
                    
                    for vlm_part in combined_vlm_parts:
                        part_length = len(vlm_part)
                        # 计算添加后的总长度（包括分隔符）
                        separator_length = 2 if current_batch else 0  # "\n\n" 的长度
                        new_length = current_length + separator_length + part_length
                        
                        # 如果添加这个部分会超过限制，先处理当前批次
                        if new_length > 4096 and current_batch:
                            batch_count += 1
                            process_batch(current_batch, batch_count, total_batches)
                            
                            # 重置批次
                            current_batch = [vlm_part]
                            current_length = part_length
                        else:
                            current_batch.append(vlm_part)
                            current_length += separator_length + part_length
                    
                    # 处理最后一个批次
                    if current_batch:
                        batch_count += 1
                        process_batch(current_batch, batch_count, total_batches)
                    
                    logger.info(f"分类 {cat_label} 分{batch_count}次提取完成，成功: {success_count}，失败: {fail_count}")
                else:
                    # 抽取字段（同一类合并后一次性抽取）
                    category_fields = field_extractor.extract_fields(
                        category,
                        subcategory,
                        combined_ocr_text,
                        combined_vlm_text
                    ) or {}

                completed += 1
                image_label = "、".join(image_nums[:5])
                if len(image_nums) > 5:
                    image_label += f"...共{len(image_nums)}张"
                elif not image_label:
                    image_label = "无有效图片"

                # 发送进度更新
                yield json.dumps({
                    'type': 'progress',
                    'category': cat_label,
                    'image_num': image_label,
                    'completed': completed,
                    'total': total_tasks,
                    'progress': (completed / total_tasks) if total_tasks > 0 else 0
                }) + '\n'

                if not category_fields:
                    continue

                # 如果该分类有抽取结果，添加到合并列表
                if category_fields:
                    # 生成分类键
                    if subcategory != category:
                        category_key = f"{category}>{subcategory}"
                    else:
                        category_key = category

                    # 保存该分类的合并结果到分类目录
                    category_result_file = category_dir / "category_merged.json"
                    try:
                        with open(category_result_file, 'w', encoding='utf-8') as f:
                            json.dump(category_fields, f, ensure_ascii=False, indent=2)
                        logger.info(f"已保存分类结果: {category_result_file}")
                    except Exception as e:
                        logger.warning(f"保存分类结果失败 {category_result_file}: {e}")

                    all_extractions.append({category_key: category_fields})

                    # 增量合并
                    current_merged = merger.merge_results(all_extractions)

                    # 保存当前结果
                    merger.save_result(current_merged, patient)

                    # 格式化HTML
                    html_content = format_crf_html(current_merged)
                    category_htmls = {}
                    for cat in categories:
                        category_htmls[cat] = format_category_html(cat, current_merged)

                    # 发送分类完成更新
                    yield json.dumps({
                        'type': 'category_complete',
                        'category': cat_label,
                        'html': html_content,
                        'category_htmls': category_htmls,
                        'json': current_merged,
                        'completed_categories': len(all_extractions),
                        'total_categories': len(category_dirs)
                    }) + '\n'

                    # 通知所有分类页面更新
                    for cat in categories:
                        if cat in current_merged:
                            yield json.dumps({
                                'type': 'update_category',
                                'category': cat,
                                'html': format_category_html(cat, current_merged)
                            }) + '\n'

            # 最终结果
            if all_extractions:
                logger.info(f"患者 {patient} CRF重新生成完成，处理分类数: {len(all_extractions)}")
                final_merged = merger.merge_results(all_extractions)
                merger.save_result(final_merged, patient)

                # 格式化HTML
                html_content = format_crf_html(final_merged)
                category_htmls = {}
                for cat in categories:
                    category_htmls[cat] = format_category_html(cat, final_merged)

                # 验证结果
                validation = merger.validate_result(final_merged)
                logger.info(f"验证结果 - 已填写分类: {validation['filled_categories']}/{validation['total_categories']}")

                # 发送最终结果
                yield json.dumps({
                    'type': 'complete',
                    'html': html_content,
                    'category_htmls': category_htmls,
                    'json': final_merged,
                    'validation': {
                        'filled_categories': validation['filled_categories'],
                        'total_categories': validation['total_categories'],
                        'empty_categories': validation['empty_categories']
                    },
                    'status': f"重新生成完成！\n已填写分类: {validation['filled_categories']}/{validation['total_categories']}\n总进度: {completed}/{total_tasks}\n处理了 {len(category_dirs)} 个分类"
                }) + '\n'
            else:
                yield json.dumps({
                    'type': 'error',
                    'error': '未找到可抽取的数据'
                }) + '\n'

        except Exception as e:
            logger.error(f"Error regenerating CRF for {patient}: {e}", exc_info=True)
            yield json.dumps({
                'type': 'error',
                'error': f'生成失败: {str(e)}'
            }) + '\n'

    response = Response(stream_with_context(generate()), mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['X-Accel-Buffering'] = 'no'
    return response


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7860, debug=True)

