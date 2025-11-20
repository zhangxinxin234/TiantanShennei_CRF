"""
系统测试脚本
用于验证各模块功能是否正常
"""

import sys
from pathlib import Path

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent))

from utils.llm_client import LLMClient
from utils.schema_parser import SchemaParser
from utils.data_loader import DataLoader
from field_routing import FieldRouter


def test_llm_client():
    """测试LLM客户端"""
    print("\n" + "="*60)
    print("测试 LLM 客户端")
    print("="*60)
    
    try:
        client = LLMClient()
        response = client.generate(
            "你好,请用一句话介绍你自己。",
            system="你是一个友好的助手。",
            verbose=True
        )
        
        if response:
            print("✓ LLM客户端工作正常")
            return True
        else:
            print("✗ LLM客户端返回空响应")
            return False
            
    except Exception as e:
        print(f"✗ LLM客户端测试失败: {e}")
        return False


def test_schema_parser():
    """测试Schema解析器"""
    print("\n" + "="*60)
    print("测试 Schema 解析器")
    print("="*60)
    
    try:
        parser = SchemaParser()
        
        # 测试加载schema
        categories = parser.get_all_categories()
        print(f"加载了 {len(categories)} 个一级分类:")
        print(f"  {', '.join(categories[:5])}...")
        
        # 测试子分类
        subcats = parser.get_all_subcategories_flat()
        print(f"\n共有 {len(subcats)} 个细粒度分类")
        
        # 测试关键词
        keywords = parser.get_subcategory_keywords()
        lab_keywords = keywords.get(("实验室检查", "本次发病相关血清免疫学相关检查"), [])
        print(f"\n实验室检查-血清免疫学 关键词数: {len(lab_keywords)}")
        print(f"  示例: {', '.join(lab_keywords[:5])}...")
        
        print("\n✓ Schema解析器工作正常")
        return True
        
    except Exception as e:
        print(f"✗ Schema解析器测试失败: {e}")
        return False


def test_data_loader():
    """测试数据加载器"""
    print("\n" + "="*60)
    print("测试 数据加载器")
    print("="*60)
    
    try:
        loader = DataLoader()
        
        # 测试列出患者
        patients = loader.get_all_patients()
        print(f"找到 {len(patients)} 个患者:")
        for p in patients:
            print(f"  - {p}")
        
        if not patients:
            print("\n注意: 未找到患者数据")
            return True
        
        # 测试加载第一个患者的数据
        patient = patients[0]
        images = loader.list_patient_images(patient)
        print(f"\n患者 {patient} 有 {len(images)} 张图片")
        
        if images:
            # 测试加载第一张图片
            img_num = images[0]
            data = loader.load_patient_data(patient, img_num)
            
            print(f"\n图片 {img_num} 数据:")
            print(f"  OCR文本长度: {len(data['ocr_text']) if data['ocr_text'] else 0}")
            print(f"  VLM文本长度: {len(data['vlm_text']) if data['vlm_text'] else 0}")
            print(f"  图片路径: {data['image_path']}")
        
        print("\n✓ 数据加载器工作正常")
        return True
        
    except Exception as e:
        print(f"✗ 数据加载器测试失败: {e}")
        return False


def test_field_router():
    """测试字段路由器"""
    print("\n" + "="*60)
    print("测试 字段路由器")
    print("="*60)
    
    try:
        router = FieldRouter()
        loader = DataLoader()
        
        patients = loader.get_all_patients()
        if not patients:
            print("跳过: 未找到患者数据")
            return True
        
        patient = patients[0]
        images = loader.list_patient_images(patient)
        
        if not images:
            print(f"跳过: 患者 {patient} 没有图片")
            return True
        
        # 测试路由第一张图片
        img_num = images[0]
        print(f"\n对患者 {patient} 的图片 {img_num} 进行路由测试...")
        
        classifications = router.route_image(patient, img_num)
        
        if classifications:
            print(f"\n路由结果:")
            for i, c in enumerate(classifications, 1):
                print(f"  {i}. {c['category']} > {c['subcategory']}")
                print(f"     置信度: {c['confidence']:.2f}")
            
            print("\n✓ 字段路由器工作正常")
            return True
        else:
            print("✗ 路由器未返回结果")
            return False
        
    except Exception as e:
        print(f"✗ 字段路由器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_all_tests():
    """运行所有测试"""
    print("\n" + "="*60)
    print("CRF自动抽取系统 - 功能测试")
    print("="*60)
    
    tests = [
        ("Schema解析器", test_schema_parser),
        ("数据加载器", test_data_loader),
        ("LLM客户端", test_llm_client),
        ("字段路由器", test_field_router),
    ]
    
    results = {}
    
    for name, test_func in tests:
        try:
            results[name] = test_func()
        except Exception as e:
            print(f"\n✗ {name} 测试异常: {e}")
            results[name] = False
    
    # 打印汇总
    print("\n" + "="*60)
    print("测试汇总")
    print("="*60)
    
    for name, passed in results.items():
        status = "✓ 通过" if passed else "✗ 失败"
        print(f"{status:8} - {name}")
    
    passed_count = sum(results.values())
    total_count = len(results)
    
    print(f"\n总计: {passed_count}/{total_count} 测试通过")
    
    if passed_count == total_count:
        print("\n🎉 所有测试通过！系统可以正常使用。")
    else:
        print("\n⚠️  部分测试失败，请检查配置和数据。")
    
    print("="*60 + "\n")


if __name__ == "__main__":
    run_all_tests()

