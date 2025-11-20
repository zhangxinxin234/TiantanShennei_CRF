"""
Schema解析工具模块
用于解析CRF-schema.json，提取字段路径和结构
"""

import json
from typing import Dict, List, Any, Set, Tuple
from pathlib import Path


class SchemaParser:
    """CRF Schema解析器"""
    
    def __init__(self, schema_path: str = None):
        """
        初始化Schema解析器
        
        Args:
            schema_path: schema文件路径，默认为None时使用项目默认路径
        """
        if schema_path is None:
            # 自动推断schema路径
            current_file = Path(__file__).resolve()
            base_dir = current_file.parent.parent.parent
            self.schema_path = base_dir / "datasets" / "CRF-schema.json"
        else:
            self.schema_path = Path(schema_path)
        
        self.schema = self._load_schema()
        self.field_categories = self._extract_categories()
        self.field_subcategories = self._extract_subcategories()
    
    def _load_schema(self) -> Dict:
        """加载schema文件"""
        try:
            with open(self.schema_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"加载schema文件失败: {e}")
            return {}
    
    def _extract_categories(self) -> List[str]:
        """提取所有一级分类（顶级字段）"""
        return list(self.schema.keys())
    
    def _extract_subcategories(self) -> Dict[str, List[str]]:
        """
        提取细粒度子分类
        从schema中自动提取复杂字段的子分类
        
        Returns:
            Dict: {大类名: [子类名列表]}
        """
        subcategories = {}
        
        # 定义需要提取子分类的复杂字段
        complex_categories = [
            "实验室检查",
            "辅助检查",
            "治疗后(出院前)复查",
            "诊断",
            "治疗"
        ]
        
        # 从schema中自动提取子分类
        for category in complex_categories:
            if category in self.schema:
                category_schema = self.schema[category]
                if isinstance(category_schema, dict):
                    # 对于"治疗"字段，需要特殊处理：提取"急性期治疗"下的子分类
                    if category == "治疗":
                        treatment_subcats = []
                        
                        # 提取急性期治疗的子分类
                        if "急性期治疗" in category_schema:
                            acute_treatment = category_schema["急性期治疗"]
                            if isinstance(acute_treatment, dict):
                                for key in acute_treatment.keys():
                                    if isinstance(acute_treatment[key], dict):
                                        treatment_subcats.append(f"急性期治疗-{key}")
                        
                        # 添加缓解期免疫治疗
                        if "缓解期免疫治疗" in category_schema:
                            treatment_subcats.append("缓解期免疫治疗")
                        
                        if treatment_subcats:
                            subcategories[category] = treatment_subcats
                        else:
                            subcategories[category] = [category]
                    else:
                        # 其他复杂字段：提取一级子字段作为子分类
                        subcats = []
                        for key in category_schema.keys():
                            # 跳过非字典值（这些是字段值，不是子分类）
                            if isinstance(category_schema[key], dict):
                                subcats.append(key)
                        
                        if subcats:
                            subcategories[category] = subcats
                        else:
                            # 如果没有子分类，使用原分类名
                            subcategories[category] = [category]
                else:
                    subcategories[category] = [category]
        
        # 其他不需要细分的类别直接使用原分类名
        for category in self.field_categories:
            if category not in subcategories:
                subcategories[category] = [category]
        
        return subcategories
    
    def get_all_categories(self) -> List[str]:
        """获取所有一级分类"""
        return self.field_categories.copy()
    
    def get_subcategories(self, category: str) -> List[str]:
        """
        获取指定大类的子分类
        
        Args:
            category: 大类名称
            
        Returns:
            List[str]: 子分类列表
        """
        return self.field_subcategories.get(category, [category])
    
    def get_all_subcategories_flat(self) -> List[Tuple[str, str]]:
        """
        获取所有(大类, 子类)元组的扁平列表
        
        Returns:
            List[Tuple[str, str]]: [(大类, 子类), ...]
        """
        result = []
        for category, subcats in self.field_subcategories.items():
            for subcat in subcats:
                result.append((category, subcat))
        return result
    
    def get_category_schema(self, category: str) -> Dict:
        """
        获取指定分类的schema
        
        Args:
            category: 分类名称
            
        Returns:
            Dict: 该分类的schema定义
        """
        return self.schema.get(category, {})
    
    def get_field_paths(self, category: str, max_depth: int = 3) -> List[str]:
        """
        获取指定分类下的所有字段路径
        
        Args:
            category: 分类名称
            max_depth: 最大深度
            
        Returns:
            List[str]: 字段路径列表，如["实验室检查.检查日期", ...]
        """
        category_schema = self.get_category_schema(category)
        paths = []
        
        def extract_paths(obj, prefix=""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{prefix}.{key}" if prefix else key
                    paths.append(current_path)
                    
                    if isinstance(value, dict) and prefix.count('.') < max_depth:
                        extract_paths(value, current_path)
            elif isinstance(obj, list):
                paths.append(f"{prefix}[]")
        
        extract_paths(category_schema, category)
        return paths
    
    def validate_field_path(self, field_path: str) -> bool:
        """
        验证字段路径是否存在
        
        Args:
            field_path: 字段路径，如"实验室检查.检查日期"
            
        Returns:
            bool: 路径是否有效
        """
        parts = field_path.split('.')
        current = self.schema
        
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return False
        
        return True
    
    def get_field_type(self, field_path: str) -> str:
        """
        获取字段类型
        
        Args:
            field_path: 字段路径
            
        Returns:
            str: 字段类型 (dict, list, str, bool, number, unknown)
        """
        parts = field_path.split('.')
        current = self.schema
        
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return "unknown"
        
        if isinstance(current, dict):
            return "dict"
        elif isinstance(current, list):
            return "list"
        elif isinstance(current, str):
            return "str"
        elif isinstance(current, bool):
            return "bool"
        elif isinstance(current, (int, float)):
            return "number"
        else:
            return "unknown"
    
    def get_subcategory_keywords(self) -> Dict[Tuple[str, str], List[str]]:
        """
        为每个(大类,子类)生成关键词列表，用于路由判断
        
        Returns:
            Dict: {(大类, 子类): [关键词列表]}
        """
        keywords_map = {
            # 实验室检查
            ("实验室检查", "本次发病相关血清免疫学相关检查"): [
                "血清", "C反应蛋白", "血沉", "ASO", "RF", "血常规", "WBC", "Hb", "PLT",
                "生化", "ALT", "AST", "BUN", "Cr", "血脂", "TG", "TC", "LDL",
                "D二聚体", "凝血", "PT", "INR", "APTT", "糖化血红蛋白",
                "免疫球蛋白", "IgG", "IgA", "IgM", "淋巴细胞亚群",
                "传染病", "HCV", "HIV", "HBsAg", "免疫全套", "ANA", "ENA",
                "ANCA", "甲状腺功能", "FT3", "FT4", "TPOAb", "补体", "C3", "C4",
                "心磷脂", "寄生虫", "肿瘤标记物", "AFP", "CEA", "病毒学", "HSV", "EBV", "CMV"
            ],
            ("实验室检查", "本次发病脑脊液检查"): [
                "脑脊液", "腰穿", "腰椎穿刺", "CSF", "压力", "mmH2O",
                "细胞总数", "WBC数", "单核", "多核", "蛋白", "氯", "糖", "血糖",
                "涂片", "TB-SPOT", "寄生虫", "囊虫", "IgG合成率",
                "CSF-ALB", "S-ALB", "CSF-IgG", "S-IgG", "OB", "寡克隆带",
                "细胞学", "嗜酸粒", "激活淋巴", "浆细胞"
            ],
            ("实验室检查", "自身抗体及病毒学检测"): [
                "自身抗体", "AQP4", "MBP", "MOG", "副肿瘤", "Hu", "Yo", "Ri",
                "自免脑抗体", "NMDAR", "LGI1", "CASPR2", "GABABR", "AMPAR",
                "抗体滴度", "CBA", "TBA", "ELISA", "细胞法"
            ],
            ("实验室检查", "病原学检测"): [
                "病原学", "PCR", "二代测序", "NGS", "宏基因组",
                "临床相关性", "阴性", "阳性"
            ],
            
            # 辅助检查
            ("辅助检查", "治疗前头MRI"): [
                "MRI", "磁共振", "头颅MRI", "颅脑MRI", "Flair", "DWI", "ADC", "SWI",
                "增强", "MRA", "科研序列", "病灶", "皮质", "皮质下", "深部",
                "脑干", "小脑", "胼胝体", "基底节", "颞内", "强化", "治疗前"
            ],
            ("辅助检查", "脑电图"): [
                "脑电图", "EEG", "慢波", "棘波", "尖波", "节律异常", "癫痫波"
            ],
            ("辅助检查", "PET_CT"): [
                "PET", "PET-CT", "PET/CT", "正电子", "FDG", "代谢", "SUV"
            ],
            ("辅助检查", "胸部CT"): [
                "胸部CT", "胸CT", "肺部CT", "纵隔", "肺窗", "纵隔窗"
            ],
            ("辅助检查", "肌电图"): [
                "肌电图", "EMG", "神经传导", "F波", "H反射"
            ],
            ("辅助检查", "PET_MR"): [
                "PET-MR", "PET/MR", "PETMR"
            ],
            ("辅助检查", "肿瘤筛查阳性发现"): [
                "肿瘤筛查", "肿瘤", "癌", "占位", "新生物", "恶性"
            ],
            ("辅助检查", "活检手术"): [
                "活检", "病理", "病理号", "穿刺", "手术", "组织学"
            ],
            
            # 治疗后复查
            ("治疗后(出院前)复查", "头MRI"): [
                "复查", "MRI复查", "治疗后", "出院前", "随访MRI"
            ],
            ("治疗后(出院前)复查", "复查腰穿和自身抗体"): [
                "复查腰穿", "复查脑脊液", "复查抗体", "治疗后腰穿", "滴度变化"
            ],
            
            # 诊断
            ("诊断", "入院诊断"): [
                "入院诊断", "初步诊断", "门诊诊断", "入院时"
            ],
            ("诊断", "出院诊断"): [
                "出院诊断", "最终诊断", "确诊", "出院时", "出院日期"
            ],
            
            # 治疗 - 注意：子分类名称是从schema中自动提取的
            # 格式为"急性期治疗-{子分类名}"，如"急性期治疗-免疫相关药物治疗"
            ("治疗", "急性期治疗-免疫相关药物治疗"): [
                "免疫治疗", "激素", "甲基强的松龙", "地塞米松", "丙球",
                "醋酸泼尼松", "美卓乐", "环磷酰胺", "免疫抑制剂",
                "急性期", "冲击治疗", "免疫相关药物"
            ],
            ("治疗", "急性期治疗-血浆置换"): [
                "血浆置换", "血浆交换", "PE", "置换次数", "置换量"
            ],
            ("治疗", "急性期治疗-血液吸附"): [
                "血液吸附", "免疫吸附", "吸附治疗", "吸附次数"
            ],
            ("治疗", "急性期治疗-急性期其他治疗"): [
                "抗病毒", "阿昔洛韦", "更昔洛韦", "神经修复",
                "鼠神经生长因子", "维生素B", "甲钴胺", "高压氧", "其他治疗"
            ],
            ("治疗", "缓解期免疫治疗"): [
                "缓解期", "维持治疗", "长期治疗", "序贯治疗", "减量"
            ],
        }
        
        # 为所有不需要细分的类别添加通用关键词
        # 获取所有一级分类
        all_categories = self.get_all_categories()
        
        for cat in all_categories:
            # 如果这个分类还没有关键词映射，添加默认关键词
            if (cat, cat) not in keywords_map:
                # 根据分类名称生成关键词
                keywords = [cat]
                # 添加一些常见的关键词变体
                if "填表日期" in cat or "填表人" in cat:
                    keywords.extend(["填表", "日期", "填表日期", "入院日期", "登记日期"])
                elif "一般信息" in cat:
                    keywords.extend(["一般信息", "基本信息", "住院号", "门诊号", "联系方式", "电话"])
                elif "人口学" in cat:
                    keywords.extend(["人口学", "性别", "年龄", "出生日期", "职业", "民族", "婚姻", "文化程度"])
                elif "个人史" in cat:
                    keywords.extend(["个人史", "吸烟", "饮酒", "饮食习惯", "肉类", "蔬菜", "水果"])
                elif "既往史" in cat:
                    keywords.extend(["既往史", "既往", "病史", "重症肌无力", "格林巴利", "皮肌炎", "干燥综合征", 
                                   "类风湿", "白塞病", "系统性红斑狼疮", "Graves", "桥本", "视神经脊髓炎", "MOGAD"])
                elif "目前口服用药" in cat:
                    keywords.extend(["目前用药", "口服用药", "用药情况", "药物", "用药史"])
                elif "家族史" in cat:
                    keywords.extend(["家族史", "家族", "遗传", "家族遗传"])
                elif "本次发病临床表现" in cat:
                    keywords.extend(["临床表现", "症状", "发病", "起病", "首发症状", "主要症状"])
                
                keywords_map[(cat, cat)] = keywords
        
        # 为所有子分类确保有关键词（包括动态生成的）
        for category, subcats in self.field_subcategories.items():
            for subcat in subcats:
                if (category, subcat) not in keywords_map:
                    # 动态生成关键词
                    keywords = [subcat]
                    # 如果子分类名包含"-"，提取各部分作为关键词
                    if "-" in subcat:
                        parts = subcat.split("-")
                        keywords.extend(parts)
                    # 添加大类名作为关键词
                    keywords.append(category)
                    keywords_map[(category, subcat)] = keywords
        
        return keywords_map
    
    def format_schema_for_prompt(self, category: str, subcategory: str = None) -> str:
        """
        格式化schema为适合LLM的提示词
        
        Args:
            category: 大类名称
            subcategory: 子类名称（可选）
            
        Returns:
            str: 格式化的schema描述
        """
        schema = self.get_category_schema(category)
        
        if subcategory and subcategory != category:
            # 如果指定了子类，尝试获取子类的schema
            if subcategory in schema:
                schema = {subcategory: schema[subcategory]}
        
        return json.dumps(schema, ensure_ascii=False, indent=2)
    
    def get_category_field_descriptions(self, category: str, subcategory: str = None) -> str:
        """
        获取分类包含的主要字段信息，用于生成路由说明
        
        Args:
            category: 大类名称
            subcategory: 子类名称（可选）
            
        Returns:
            str: 字段说明文本
        """
        # 获取该分类的schema
        category_schema = self.get_category_schema(category)
        
        # 如果指定了子类，获取子类的schema
        if subcategory and subcategory != category:
            if subcategory in category_schema:
                target_schema = category_schema[subcategory]
            else:
                # 处理"治疗"分类的特殊格式（如"急性期治疗-免疫相关药物治疗"）
                if category == "治疗" and "-" in subcategory:
                    parts = subcategory.split("-", 1)
                    if len(parts) == 2 and parts[0] in category_schema:
                        parent = category_schema[parts[0]]
                        if isinstance(parent, dict) and parts[1] in parent:
                            target_schema = parent[parts[1]]
                        else:
                            target_schema = category_schema
                    else:
                        target_schema = category_schema
                else:
                    target_schema = category_schema
        else:
            target_schema = category_schema
        
        # 提取主要字段名称（只提取第一层和第二层字段，避免太详细）
        field_names = []
        
        def extract_field_names(obj, depth=0, max_depth=2):
            """递归提取字段名称"""
            if depth >= max_depth or not isinstance(obj, dict):
                return
            
            for key, value in obj.items():
                # 跳过一些不重要的字段
                if key in ["是否有", "是否完成", "是否", "情况", "结果", "选择"]:
                    continue
                
                # 添加字段名
                if key not in field_names:
                    field_names.append(key)
                
                # 如果是字典，继续递归（但限制深度）
                if isinstance(value, dict) and depth < max_depth - 1:
                    # 对于布尔值字典（选项字段），不继续深入
                    if not all(isinstance(v, bool) for v in value.values() if isinstance(v, bool)):
                        extract_field_names(value, depth + 1, max_depth)
        
        extract_field_names(target_schema)
        
        # 根据分类生成特定的说明
        descriptions = {
            "填表日期及填表人": "包含首次登记日期、入院日期等时间信息",
            "一般信息": "包含住院号、门诊号、联系方式（宅电、手机等）等基本信息",
            "人口学特征": "包含性别、身高、体重、利手、职业、民族、出生日期、出生地、久居地、婚姻状况、医疗费用、文化程度、饮食习惯、家庭人均月收入等人口学信息",
            "个人史": "包含吸烟史（是否吸烟、每日吸烟支数、吸烟年数等）、饮酒史（是否饮酒、饮酒频率、白酒/啤酒/红酒摄入量等）、生育史（女性，妊娠次数、生产次数）、体育锻炼情况等个人生活习惯信息",
            "既往史": "包含系统性疾病（高血压、糖尿病、冠心病、病毒性脑炎、其他神经系统疾病、泌尿系统疾病、肝脏疾病、消化系统疾病、呼吸系统疾病、肿瘤史等）、自身免疫性疾病（重症肌无力、格林巴利综合征、皮肌炎、干燥综合征、类风湿性关节炎、白塞病、系统性红斑狼疮、Graves病、桥本甲状腺炎、视神经脊髓炎谱系疾病、MOGAD等）等既往疾病史",
            "目前口服用药情况": "包含是否用药、抗焦虑抑郁药物、自身免疫性疾病用药（激素、丙球、血浆置换、血浆吸附、环磷酰胺、利妥昔单抗、受体单抗、甲氨蝶呤、他克莫司等）、抗癫痫药物、抗肿瘤药物、其他用药等当前用药信息",
            "家族史": "包含父、母、兄弟姐妹、子女的过敏性疾病、重症肌无力、格林巴利综合征、皮肌炎、干燥综合征、类风湿性关节炎、白塞病、系统性红斑狼疮、Graves病、桥本甲状腺炎、黏膜病等家族遗传疾病史",
            "本次发病临床表现": "包含本次是否明确临床发作、本次发病日期、是否先就诊于精神科、起病形式（急性/亚急性/慢性）、发病诱因（感冒、腹泻、疫苗接种、特殊治疗、疲劳、精神压力、过敏、妊娠、产后、停用药物、手术等）、本次发病临床症状（头痛、癫痫发作、行为异常、精神障碍、认知功能下降、面额肌张力障碍、口面肌张力障碍、中枢性低通气、僵人综合征、小脑性共济失调、脑干症状、斜视性眼震挛-肌震挛综合症、自主神经功能障碍、周围神经高兴奋性、震颤、睡眠障碍等）",
            "实验室检查": {
                "本次发病相关血清免疫学相关检查": "包含检查日期、检查时机、C反应蛋白、血沉、ASO、RF、血常规（WBC、Hb、PLT、EO）、生化（ALT、AST、ALP、γGT、BUN、Cr、eGFR）、血脂（TG、TC、LDL、HDL）、D二聚体、凝血项（PT、INR、APTT、TT）、糖化血红蛋白、免疫球蛋白（IgG、IgA、IgM）、淋巴细胞亚群、传染病（HCV、HIV、AntiTP、HBsAg等）、免疫全套（ANA、ENA、nRNP、SM、SSA、SSB等）、ANCA抗体谱、甲状腺功能、补体、心磷脂抗体、血寄生虫抗体、肿瘤标记物、血清病毒学等",
                "本次发病脑脊液检查": "包含检查日期、检查时机、压力、细胞总数、WBC数、细胞比例（单核、多核）、脑脊液蛋白、脑脊液氯、脑脊液糖、同期血糖、脑脊液涂片、脑脊液TB-SPOT、脑脊液寄生虫、24h IgG合成率、CSF-ALB、S-ALB、CSF-IgG、S-IgG、脑脊液特异性OB、脑脊液细胞学等",
                "自身抗体及病毒学检测": "包含血清和脑脊液的AQP4抗体、MBP抗体、MOG抗体、副肿瘤抗体（Hu、Yo、Ri、CV2等）、自免脑抗体（NMDAR、LGI1、CASPR2、GABABR、AMPAR等）、病毒学（HSV-1、RUB、TOX、EBVCA、EBEA、EBNA、CMV、HSV-2、COXVA16等）检测结果、检测方法（ELISA、CBA、TBA、细胞法）、检测地点、抗体滴度等",
                "病原学检测": "包含血清和脑脊液的PCR法、二代测序（NGS）等病原学检测结果及临床相关性"
            },
            "辅助检查": {
                "治疗前头MRI": "包含检查日期、MRI号、MRI序列（Flair、DWI、ADC、SWI、增强、MRA等）、是否有异常、病灶位置（皮质、皮质下、深部、脑干、小脑、胼胝体、基底节、颞内等）、是否有强化等",
                "脑电图": "包含检查日期、完成地点、结果（慢波、棘/尖波、节律异常等）",
                "PET_CT": "包含检查日期、检查地点、检查部位（头部、全身）、检查结果等",
                "胸部CT": "包含检查日期、完成地点等",
                "肌电图": "包含检查日期、完成地点等",
                "PET_MR": "包含检查日期、检查地点、结果部位、检查结果等",
                "肿瘤筛查阳性发现": "包含肿瘤筛查结果",
                "活检手术": "包含手术日期、地点、部位、病理描述等"
            },
            "治疗后(出院前)复查": {
                "头MRI": "包含复查日期、MRI号、MRI序列、是否有病灶、病灶位置、是否有强化、与发病前MR是否有变化等",
                "复查腰穿和自身抗体": "包含复查日期、检查时机、压力、细胞总数、WBC数、细胞比例、脑脊液蛋白、脑脊液氯、脑脊液糖、同期血糖、24h IgG合成率、CSF-ALB、S-ALB、CSF-IgG、S-IgG、CSF特异性OB、自免脑抗体（血清和脑脊液的抗体类型、滴度、检测公司、方法等）"
            },
            "诊断": {
                "入院诊断": "包含主要诊断（病毒性脑炎、自身免疫性脑炎等）及其确诊/可能状态、时相等",
                "出院诊断": "包含出院日期、确诊日期、确诊于第几次临床发作时、主要诊断（病毒性脑炎、自身免疫性脑炎等）及其确诊/可能状态、时相等"
            },
            "治疗": {
                "急性期治疗-免疫相关药物治疗": "包含免疫相关药物治疗（甲基强的松龙、地塞米松、丙球、醋酸泼尼松、美卓乐、环磷酰胺等）的开始日期、剂量、序贯减量、停药日期、不良反应、停药原因等",
                "急性期治疗-血浆置换": "包含血浆置换的开始日期、置换次数、共约ml等",
                "急性期治疗-血液吸附": "包含血液吸附的开始日期、治疗次数、共约ml等",
                "急性期治疗-急性期其他治疗": "包含抗病毒（阿昔洛韦、更昔洛韦、膦甲酸钠注射液等）、其他自身免疫性疾病的合并用药、神经修复治疗（鼠神经生长因子、维生素B1、甲钴胺、高压氧等）、症状好转出现至免疫治疗几天以后等",
                "缓解期免疫治疗": "包含缓解期免疫治疗药物（甲基强的松龙、地塞米松、丙球、醋酸泼尼松、美卓乐、环磷酰胺等）的开始日期、剂量、序贯减量、停药日期、不良反应、停药原因等"
            }
        }
        
        # 如果有关键字说明，使用关键字说明
        if category in descriptions:
            if isinstance(descriptions[category], dict) and subcategory:
                if subcategory in descriptions[category]:
                    return descriptions[category][subcategory]
            elif isinstance(descriptions[category], str):
                return descriptions[category]
        
        # 否则，根据提取的字段名生成说明
        if field_names:
            # 限制字段数量，避免太长
            display_fields = field_names[:15]
            fields_str = "、".join(display_fields)
            if len(field_names) > 15:
                fields_str += f"等（共{len(field_names)}个字段）"
            return f"包含{fields_str}等信息"
        else:
            return "包含相关信息"

