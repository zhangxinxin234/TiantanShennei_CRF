"""
LLM客户端封装模块
封装readme中的generate函数为可复用的LLM客户端
"""

import requests
from typing import List, Tuple, Optional, Dict, Any
from colorama import init, Fore, Back, Style

# 配置
DEFAULT_HOST = "116.115.69.238"
DEFAULT_MODEL = "qwen3-30B-A3B"
DEFAULT_PORT = 7944
DEFAULT_TEMPERATURE = 0.01
DEFAULT_TOP_P = 0.1

# 颜色设置
red_color = Fore.LIGHTRED_EX
yellow_color = Fore.LIGHTYELLOW_EX
end_color = Fore.RESET + Back.RESET + Style.RESET_ALL


class LLMClient:
    """LLM客户端类"""
    
    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        model: str = DEFAULT_MODEL,
        temperature: float = DEFAULT_TEMPERATURE,
        top_p: float = DEFAULT_TOP_P
    ):
        """
        初始化LLM客户端
        
        Args:
            host: LLM服务主机地址
            port: LLM服务端口
            model: 使用的模型名称
            temperature: 生成温度参数
            top_p: Top-p采样参数
        """
        self.host = host
        self.port = port
        self.model = model
        self.temperature = temperature
        self.top_p = top_p
        self.url = f"http://{host}:{port}/v1/chat/completions"
        
    def generate(
        self,
        input_text: str,
        history: List[Tuple[str, str]] = None,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        max_retries: int = 3,
        timeout: int = 300,
        verbose: bool = True
    ) -> str:
        """
        生成LLM响应
        
        Args:
            input_text: 用户输入文本
            history: 历史对话列表，格式为[(query, response), ...]
            system: 系统提示词
            temperature: 生成温度（如果为None则使用默认值）
            top_p: Top-p采样（如果为None则使用默认值）
            max_retries: 最大重试次数
            timeout: 请求超时时间（秒）
            verbose: 是否打印输出
            
        Returns:
            str: LLM生成的回复
        """
        if history is None:
            history = []
            
        # 构建对话
        conversation = []
        
        if system is not None:
            conversation.append({'role': 'system', 'content': system})
        else:
            conversation.append({'role': 'system', 'content': "You are a helpful assistant."})
        
        for query_h, response_h in history:
            conversation.append({'role': 'user', 'content': query_h})
            conversation.append({'role': 'assistant', 'content': response_h})
        
        conversation.append({'role': 'user', 'content': input_text})
        
        # 准备请求数据
        data = {
            "model": self.model,
            "stream": False,
            "top_p": top_p if top_p is not None else self.top_p,
            "temperature": temperature if temperature is not None else self.temperature,
            "chat_template_kwargs": {
                "enable_thinking": False
            },
            "messages": conversation
        }
        
        headers = {"Content-Type": "application/json"}
        
        # 重试机制
        for attempt in range(max_retries):
            try:
                response = requests.request(
                    "POST", 
                    self.url, 
                    headers=headers, 
                    json=data, 
                    stream=False, 
                    timeout=timeout
                )
                response_json = response.json()
                
                if "choices" not in response_json or len(response_json["choices"]) == 0:
                    raise ValueError("Invalid response format: no choices found")
                
                message = response_json["choices"][0]["message"]
                answer = message["content"]
                
                if verbose:
                    print(red_color, answer, end_color)
                
                return answer
                
            except requests.exceptions.Timeout:
                print(yellow_color, f"请求超时 (尝试 {attempt + 1}/{max_retries})", end_color)
                if attempt == max_retries - 1:
                    return ""
                    
            except requests.exceptions.RequestException as e:
                print(yellow_color, f"请求错误: {e} (尝试 {attempt + 1}/{max_retries})", end_color)
                if attempt == max_retries - 1:
                    return ""
                    
            except (KeyError, ValueError, IndexError) as e:
                print(yellow_color, f"响应解析错误: {e} (尝试 {attempt + 1}/{max_retries})", end_color)
                if attempt == max_retries - 1:
                    return ""
                    
            except Exception as e:
                print(yellow_color, f"未知错误: {e} (尝试 {attempt + 1}/{max_retries})", end_color)
                if attempt == max_retries - 1:
                    return ""
        
        return ""
    
    def _fix_json_common_errors(self, json_text: str) -> str:
        """
        尝试修复常见的 JSON 格式错误
        
        Args:
            json_text: 可能有错误的 JSON 文本
            
        Returns:
            str: 修复后的 JSON 文本
        """
        import re
        
        # 修复常见的错误模式
        fixed = json_text
        
        # 1. 修复缺少引号的键名（在冒号前但不是引号的情况）
        # 例如: {key:value} -> {"key":value}
        fixed = re.sub(r'([{,]\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*:', r'\1"\2":', fixed)
        
        # 2. 修复缺少逗号的情况（在值后直接跟引号键名）
        # 例如: "value""key" -> "value","key"
        fixed = re.sub(r'("\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*":', r'\1,\2":', fixed)
        fixed = re.sub(r'(\]\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*":', r'\1,\2":', fixed)
        fixed = re.sub(r'(\}\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*":', r'\1,\2":', fixed)
        
        # 3. 修复 true/false/null 后缺少逗号的情况
        fixed = re.sub(r'(true|false|null)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*":', r'\1,\2":', fixed)
        fixed = re.sub(r'(true|false|null)\s*"', r'\1,"', fixed)
        
        # 3.5. 修复数字后缺少逗号的情况
        fixed = re.sub(r'(\d+)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*":', r'\1,\2":', fixed)
        fixed = re.sub(r'(\d+)\s*"', r'\1,"', fixed)
        
        # 3.6. 修复对象后缺少逗号的情况
        fixed = re.sub(r'(\})\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*":', r'\1,\2":', fixed)
        fixed = re.sub(r'(\})\s*"', r'\1,"', fixed)
        
        # 4. 修复不匹配的引号（移除多余的引号）
        # 例如: ""value"" -> "value"
        fixed = re.sub(r'""([^"]*?)""', r'"\1"', fixed)
        
        # 5. 尝试提取完整的 JSON 对象（通过匹配括号）
        # 找到第一个 { 和最后一个匹配的 }
        first_brace = fixed.find('{')
        if first_brace >= 0:
            brace_count = 0
            last_brace = first_brace
            for i in range(first_brace, len(fixed)):
                if fixed[i] == '{':
                    brace_count += 1
                elif fixed[i] == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        last_brace = i
                        break
            
            if brace_count == 0:
                # 找到了完整的 JSON 对象
                fixed = fixed[first_brace:last_brace + 1]
            elif brace_count > 0:
                # JSON 被截断，尝试补全缺失的括号
                fixed = fixed[first_brace:] + '}' * brace_count
        
        return fixed
    
    def _extract_complete_json(self, text: str) -> str:
        """
        尝试从文本中提取完整的 JSON 对象
        
        Args:
            text: 包含 JSON 的文本
            
        Returns:
            str: 提取的 JSON 文本，如果无法提取则返回原文本
        """
        import re
        
        # 方法1: 提取第一个完整的 {} 块
        first_brace = text.find('{')
        if first_brace >= 0:
            brace_count = 0
            last_brace = first_brace
            for i in range(first_brace, len(text)):
                if text[i] == '{':
                    brace_count += 1
                elif text[i] == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        last_brace = i
                        return text[first_brace:last_brace + 1]
        
        # 方法2: 使用正则表达式提取
        json_match = re.search(r'(\{.*\})', text, re.DOTALL)
        if json_match:
            return json_match.group(1)
        
        return text
    
    def generate_json(
        self,
        input_text: str,
        history: List[Tuple[str, str]] = None,
        system: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        生成JSON格式的响应
        
        Args:
            input_text: 用户输入文本
            history: 历史对话列表
            system: 系统提示词
            **kwargs: 其他传递给generate的参数
            
        Returns:
            Dict: 解析后的JSON对象，如果解析失败返回空字典
        """
        import json
        import re
        
        response = self.generate(input_text, history, system, **kwargs)
        
        if not response:
            return {}
        
        # 尝试直接解析
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass
        
        # 尝试提取```json...```块
        json_match = re.search(r'```json\s*\n(.*?)\n```', response, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                # 尝试修复后解析
                fixed = self._fix_json_common_errors(json_match.group(1))
                try:
                    return json.loads(fixed)
                except json.JSONDecodeError:
                    pass
        
        # 尝试提取完整的 JSON 对象
        extracted_json = self._extract_complete_json(response)
        if extracted_json != response:
            try:
                return json.loads(extracted_json)
            except json.JSONDecodeError:
                # 尝试修复后解析
                fixed = self._fix_json_common_errors(extracted_json)
                try:
                    return json.loads(fixed)
                except json.JSONDecodeError as e:
                    # 记录详细的 JSON 解析错误信息
                    error_pos = getattr(e, 'pos', None)
                    if error_pos and error_pos < len(fixed):
                        start = max(0, error_pos - 100)
                        end = min(len(fixed), error_pos + 100)
                        error_context = fixed[start:end]
                        print(yellow_color, f"JSON解析错误位置 {error_pos}: ...{error_context}...", end_color)
        
        # 尝试提取{}或[]块（使用非贪婪匹配）
        brace_match = re.search(r'(\{.*?\})', response, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(1))
            except json.JSONDecodeError:
                # 尝试修复后解析
                fixed = self._fix_json_common_errors(brace_match.group(1))
                try:
                    return json.loads(fixed)
                except json.JSONDecodeError as e:
                    # 记录详细的 JSON 解析错误信息
                    json_text = fixed
                    error_pos = getattr(e, 'pos', None)
                    if error_pos and error_pos < len(json_text):
                        start = max(0, error_pos - 100)
                        end = min(len(json_text), error_pos + 100)
                        error_context = json_text[start:end]
                        print(yellow_color, f"JSON解析错误位置 {error_pos}: ...{error_context}...", end_color)
        
        # 显示更详细的错误信息
        error_preview = response[:500] if len(response) > 500 else response
        if len(response) > 500:
            error_preview += "..."
        print(yellow_color, f"无法解析JSON响应 (长度: {len(response)}): {error_preview}", end_color)
        
        # 尝试找到 JSON 的开始位置
        first_brace = response.find('{')
        first_bracket = response.find('[')
        if first_brace >= 0 or first_bracket >= 0:
            json_start = min(first_brace if first_brace >= 0 else len(response),
                           first_bracket if first_bracket >= 0 else len(response))
            print(yellow_color, f"JSON可能从位置 {json_start} 开始", end_color)
        
        return {}


# 便捷函数（保持与readme.md中原函数的兼容性）
def generate(
    input: str, 
    model: str = DEFAULT_MODEL, 
    port: int = DEFAULT_PORT, 
    history: List[Tuple[str, str]] = None,
    host: str = DEFAULT_HOST, 
    temperature: float = DEFAULT_TEMPERATURE, 
    top_p: float = DEFAULT_TOP_P, 
    system: Optional[str] = None
) -> str:
    """
    便捷函数，与readme.md中的generate函数保持兼容
    
    Args:
        input: 用户输入
        model: 模型名称
        port: 端口号
        history: 历史对话
        host: 主机地址
        temperature: 温度参数
        top_p: top_p参数
        system: 系统提示词
        
    Returns:
        str: LLM响应
    """
    if history is None:
        history = []
        
    client = LLMClient(host=host, port=port, model=model, temperature=temperature, top_p=top_p)
    return client.generate(input, history=history, system=system)

