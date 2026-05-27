# -*- coding: utf-8 -*-
"""
WE Learn 自动答题脚本 v3.6
====================
支持题型：单选题 / 多选题 / 填空题 / 长填空 / 段落翻译 / 写作题（AI生成）
用法：
  1. 设置环境变量 DEEPSEEK_API_KEY（用于写作题 AI 生成）
  2. 修改 Cfg 类中的 cid / classid / sco 等参数
  3. 运行脚本，选择模式即可
"""

import os
import time
import re
import sys
from dataclasses import dataclass, field
from bs4 import BeautifulSoup
from DrissionPage import ChromiumPage, ChromiumOptions
import requests


# ==================== 配置 ====================
@dataclass
class Cfg:
    cid: str = "2420"
    classid: str = "694332"
    sco: str = "3-4-5"
    browser: str = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    WP: float = 4.0
    WE: float = 5.0
    WF: float = 0.2
    WS: float = 2.0
    SKIP: list = field(default_factory=lambda: [
        "Words & Expressions",
        "Project",
        "Warm-up",
        "课程说明"
    ])


cfg = Cfg()


def esc(s):
    return s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").replace("\r", " ")


# ==================== 提取答案 ====================
def extract(soup):
    ans = {}
    # 1) 单选题 choice
    for c in soup.find_all(attrs={"data-controltype": "choice"}):
        qid = c.get("data-id", "")
        if not qid:
            continue
        for i, o in enumerate(c.find_all("li")):
            if "data-solution" in o.attrs:
                t = o.get_text(strip=True)
                m = re.search(r"([A-D])\.", t)
                ans[qid] = {"t": "c", "a": m.group(1) if m else t, "i": i}
                break
    # 2) 填空题 filling
    for f in soup.find_all(attrs={"data-controltype": "filling"}):
        qid = f.get("data-id", "")
        if not qid:
            continue
        inp = f.find("input", attrs={"data-itemtype": "input"})
        if inp and inp.get("data-solution"):
            ans[qid] = {"t": "f", "a": inp["data-solution"].strip()}
    # 3) 长填空 fillinglong
    for f in soup.find_all(attrs={"data-controltype": "fillinglong"}):
        qid = f.get("data-id", "")
        if not qid:
            continue
        ta = f.find("textarea", attrs={"data-itemtype": "textarea"})
        if ta and ta.get("data-solution"):
            ans[qid] = {"t": "fl", "a": ta["data-solution"].strip()}
    # 4) 多选题 multichoice
    for mc in soup.find_all(attrs={"data-controltype": "multichoice"}):
        qid = mc.get("data-id", "")
        if not qid:
            continue
        ul = mc.find("ul", attrs={"data-itemtype": "options"})
        if not ul:
            continue
        correct_texts = []
        for li in ul.find_all("li"):
            if li.get("data-solution") is not None:
                spans = li.find_all("span")
                t = spans[-1].get_text(strip=True) if spans else li.get_text(strip=True)
                correct_texts.append(t)
        if correct_texts:
            ans[qid] = {"t": "mc", "a": correct_texts}
    # 5) 段落翻译 / result 兜底
    for pt in soup.find_all(attrs={"data-itemtype": "result"}):
        qid = pt.get("data-id", "")
        if not qid:
            parent = pt.find_parent(attrs={"data-id": True})
            qid = parent.get("data-id", "") if parent else ""
        if not qid:
            continue
        if qid in ans:
            continue
        ans[qid] = {"t": "pt", "a": pt.get_text(strip=True)}
    # 6) 写作题 writing
    for w in soup.find_all(attrs={"data-controltype": "writing"}):
        qid = w.get("data-id", "")
        if not qid:
            continue
        direction = soup.find(class_="direction")
        topic = direction.get_text(" ", strip=True) if direction else ""
        ans[qid] = {"t": "w", "a": topic}

    return ans


# ==================== Bot ====================
class Bot:
    def __init__(self):
        self.p = None
        self.st = {"n": 0, "fill": 0, "sub": 0, "skip": 0}

    def start(self, url=None):
        print(">> 启动浏览器...")
        co = ChromiumOptions()
        co.set_browser_path(cfg.browser)
        self.p = ChromiumPage(co)

        if url is None:
            url = f"https://welearn.sflep.com/student/studycourse.aspx?cid={cfg.cid}&classid={cfg.classid}&sco={cfg.sco}"

        self.p.get(url)
        time.sleep(cfg.WP)
        if "login" in self.p.url.lower() or "weixin" in self.p.url:
            print("!! 未登录！请登录后重试")
            return False
        print("OK", self.p.title)
        return True

    def scan(self):
        soup = BeautifulSoup(self.p.html, "lxml")
        exs = []
        for li in soup.find_all("li", id=re.compile(r"^liSCO_")):
            sco = li.get("id", "").replace("liSCO_", "")
            a = li.find("a")
            if not a:
                continue
            name = a.get_text(strip=True)
            oc = a.get("onclick", "")
            if not oc.startswith("SelectSCO"):
                continue
            done = "course_disable" in li.get("class", [])
            skip = any(k in name for k in cfg.SKIP)
            exs.append({"sco": sco, "name": name, "done": done, "skip": skip})
        return exs

    def scan_course(self):
        base_url = f"https://welearn.sflep.com/student/studycourse.aspx?cid={cfg.cid}&classid={cfg.classid}"
        print(f"\n[*] 加载课程主页，等待练习列表渲染...")
        self.p.get(base_url)
        time.sleep(3)

        exs = []
        for attempt in range(10):
            time.sleep(1.5)
            exs = self.scan()
            if exs:
                print(f"   [✓] 第 {attempt+1} 次尝试，找到 {len(exs)} 个练习")
                break
            print(f"   [.] 第 {attempt+1} 次尝试，列表尚未渲染，继续等待...")
            try:
                self.p.run_js('''
                    var all = document.querySelectorAll('a, button, span, div');
                    for(var b of all){
                        var t = (b.textContent||'').trim();
                        if(t.includes('展开') || t.includes('全部')){ b.click(); break; }
                    }
                ''')
            except:
                pass
        else:
            print("   [!] 等待超时，尝试最后扫描...")
            exs = self.scan()

        if not exs:
            print("   [✗] 未找到练习列表！请确认已登录且课程 ID 正确。")
            return []

        todo = [e for e in exs if not e["done"] and not e["skip"]]
        done_count = sum(1 for e in exs if e["done"])
        skip_count = sum(1 for e in exs if e["skip"])

        print(f"  总练习: {len(exs)} | 已完成: {done_count} | 跳过: {skip_count} | 待完成: {len(todo)}")
        for e in todo:
            print(f"    - [{e['sco']}] {e['name']}")
        return todo

    def click_exercise(self, sco):
        js = f"""
        var list = document.querySelectorAll('a[onclick*="{sco}"]');
        if(list.length > 0) list[0].click();
        """
        self.p.run_js(js)
        time.sleep(cfg.WE)

    def get_iframe_html(self):
        try:
            frames = self.p.get_frames()
            if frames:
                return frames[0].html
        except:
            pass
        return None

    def has_controls(self, h):
        if not h:
            return False
        for t in ["choice", "filling", "fillinglong", "multichoice", "writing"]:
            if f'data-controltype="{t}"' in h:
                return True
        if 'data-itemtype="result"' in h:
            return True
        return False

    def fill_choice(self, qid, idx):
        try:
            js = f"""
            (function(){{
                var q = document.querySelector('[data-id="{qid}"]');
                if(!q) return false;
                var opts = q.querySelectorAll('li');
                if(opts[{idx}]) opts[{idx}].click();
                return true;
            }})()
            """
            return self.p.get_frames()[0].run_js(js)
        except:
            return False

    def fill_input(self, qid, val_text):
        try:
            v = esc(val_text)
            js = f"""
            (function(){{
                var q = document.querySelector('[data-id="{qid}"]');
                var i = q?.querySelector('input');
                if(!i) return false;
                if(i.readOnly) i.removeAttribute('readonly');
                i.value = '{v}';
                i.dispatchEvent(new Event('input'));
                return true;
            }})()
            """
            return self.p.get_frames()[0].run_js(js)
        except:
            return False

    def fill_textarea(self, qid, val_text):
        try:
            v = esc(val_text)
            js = f"""
            (function(){{
                var q = document.querySelector('[data-id="{qid}"]');
                var t = q?.querySelector('textarea');
                if(!t) return false;
                t.value = '{v}';
                t.dispatchEvent(new Event('input'));
                return true;
            }})()
            """
            return self.p.get_frames()[0].run_js(js)
        except:
            return False

    def fill_multichoice(self, qid):
        try:
            js = f"""
            (function(){{
                var q = document.querySelector('[data-id="{qid}"]');
                if(!q) return 0;
                var ul = q.querySelector('ul[data-itemtype="options"]');
                if(!ul) return 0;
                var lis = ul.querySelectorAll('li');
                var count = 0;
                for(var i=0; i<lis.length; i++){{
                    if(lis[i].hasAttribute('data-solution')){{
                        lis[i].click();
                        count++;
                    }}
                }}
                return count;
            }})()
            """
            result = self.p.get_frames()[0].run_js(js)
            print(f"    → 多选 [{qid}]: clicked={result}")
            return result
        except Exception as e:
            print(f"    → 多选异常: {e}")
            return 0

    def fill_writing(self, qid, val_text):
        try:
            v = esc(val_text)
            js = f"""
            (function(){{
                var wp = document.querySelector('.writting_pageBox');
                if(wp) wp.style.display = 'block';
                var q = document.querySelector('[data-id="{qid}"]');
                var t = q?.querySelector('textarea');
                if(!t) return false;
                if(t.readOnly) t.removeAttribute('readonly');
                t.value = '{v}';
                t.dispatchEvent(new Event('input'));
                t.dispatchEvent(new Event('change'));
                return true;
            }})()
            """
            result = self.p.get_frames()[0].run_js(js)
            print(f"    → 写作 [{qid}]: 已填入 {len(val_text)} 字符")
            return result
        except Exception as e:
            print(f"    → 写作异常: {e}")
            return False

    def get_essay(self, topic=""):
        """
        调用 DeepSeek API 生成英语作文。
        需要设置环境变量 DEEPSEEK_API_KEY。
        """
        FALLBACK_ESSAY = """
            Technology has transformed every aspect of our lives in the modern era.
            From communication to education, the impact of digital innovation is profound.
            We must embrace these changes while being mindful of their implications.
            The key is to harness technology as a tool for human flourishing,
            rather than allowing it to dictate the terms of our existence.
            Through careful reflection and responsible use, we can ensure that
            technological progress serves the greater good of society.
        """

        api_key = os.environ.get("DEEPSEEK_API_KEY", "")
        if not api_key:
            print("    ⚠ 未设置 DEEPSEEK_API_KEY 环境变量，使用备用范文")
            return FALLBACK_ESSAY

        url = "https://api.deepseek.com/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        prompt = f"""Write a well-structured English essay of about 350-400 words based on the following topic.
    The essay must have a clear introduction, body paragraphs, and a conclusion.
    Topic: {topic}
    Requirements:
    - Use formal academic English appropriate for a college writing assignment
    - Include specific examples where appropriate
    - Structure: introduction → body (2-3 paragraphs) → conclusion
    - Do NOT use markdown formatting, just plain text with paragraph breaks
    - Address all sub-questions mentioned in the topic"""
        try:
            resp = requests.post(url, headers=headers, json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7,
                "max_tokens": 2000
            }, timeout=60)
            data = resp.json()
            essay = data["choices"][0]["message"]["content"].strip()
            print(f"    → AI 生成作文成功 ({len(essay)} 字符)")
            return essay
        except Exception as e:
            print(f"    ⚠ AI API 失败: {e}，使用备用范文")
            return FALLBACK_ESSAY

    def fill_all(self, ans, sco=""):
        cnt = 0
        for qid, info in ans.items():
            ok = False
            if info["t"] == "c":
                ok = self.fill_choice(qid, info["i"])
            elif info["t"] == "f":
                ok = self.fill_input(qid, info["a"])
            elif info["t"] == "fl":
                ok = self.fill_textarea(qid, info["a"])
            elif info["t"] == "pt":
                ok = self.fill_textarea(qid, info["a"])
            elif info["t"] == "mc":
                ok = self.fill_multichoice(qid)
            elif info["t"] == "w":
                essay = self.get_essay(info["a"])
                ok = self.fill_writing(qid, essay)
            if ok:
                cnt += 1
            time.sleep(cfg.WF)
        return cnt

    def click_submit(self):
        try:
            print("    → 点击提交按钮...")
            iframe = self.p.get_frames()[0]

            try:
                self.p.run_js("window.confirm = function(){return true;}")
                iframe.run_js("window.confirm = function(){return true;}")
            except:
                pass

            iframe.run_js('''
                let btn = document.querySelector('a[data-controltype="submit"]') ||
                          document.querySelector('.cmd_cmd_submit') ||
                          document.querySelector('.cmd_submit');
                if (btn) btn.click();
            ''')
            time.sleep(2)

            print("    → 精准定位弹窗的「是」按钮...")
            js_confirm = '''
                let buttons = document.querySelectorAll("button, a");
                for(let btn of buttons){
                    if(btn.textContent.trim() === "是"){
                        btn.click();
                        return 1;
                    }
                }
                return 0;
            '''

            found = False
            for _ in range(15):
                try:
                    if iframe.run_js(js_confirm) == 1:
                        print("    → ✅ 在 iframe 内成功点击「是」按钮！")
                        found = True
                        break
                except:
                    pass
                try:
                    if self.p.run_js(js_confirm) == 1:
                        print("    → ✅ 在父页面成功点击「是」按钮！")
                        found = True
                        break
                except:
                    pass
                time.sleep(0.5)

            if not found:
                print("    → 未检测到弹窗按钮（可能已自动确认）")

            time.sleep(2)
            return True
        except Exception as e:
            print(f"    → 提交异常: {e}")
            return False

    def process_one(self, item):
        self.st["n"] += 1
        print(f"\n[{self.st['n']}] {item['name']}")

        self.click_exercise(item["sco"])
        html = self.get_iframe_html()

        if not html or not self.has_controls(html):
            self.st["skip"] += 1
            return

        ans = extract(BeautifulSoup(html, "lxml"))
        if not ans:
            print("  → 未找到答案")
            return

        for qid, info in ans.items():
            t = info["t"]
            a = info["a"]
            if t == "mc":
                print(f"    多选 {qid}: {a}")
            else:
                print(f"    {t} {qid}: {a}")

        filled = self.fill_all(ans, item["sco"])
        print(f"  → 已填写 {filled}/{len(ans)}")

        print("  → 开始提交...")
        if self.click_submit():
            self.st["sub"] += 1
            print("  → 提交成功！")

    def run(self):
        print("=" * 50)
        print(" WE Learn 自动答题 v3.6")
        print("=" * 50)

        if not self.start():
            return

        exs = self.scan()
        todo = [e for e in exs if not e["done"] and not e["skip"]]
        print(f"待完成练习：{len(todo)} 个")
        input("按回车开始...")

        for item in todo:
            self.process_one(item)

        print("\n完成！")
        input("按回车退出")

    def run_auto(self):
        print("=" * 50)
        print(" WE Learn 全自动答题 v3.6（自动扫描模式）")
        print("=" * 50)

        base_url = f"https://welearn.sflep.com/student/studycourse.aspx?cid={cfg.cid}&classid={cfg.classid}"
        if not self.start(base_url):
            return

        todo = self.scan_course()
        if not todo:
            print("\n🎉 所有练习已完成或无法扫描！")
            input("按回车退出...")
            return

        print(f"\n共 {len(todo)} 个待完成练习")
        input("按回车开始自动答题...")

        for i, item in enumerate(todo):
            print(f"\n▶ 进度: {i+1}/{len(todo)}")
            try:
                self.process_one(item)
            except Exception as e:
                print(f"  !! 处理异常: {e}")
                try:
                    self.p.get(base_url)
                    time.sleep(cfg.WP)
                except:
                    pass

        print("\n" + "=" * 50)
        print(" 完成汇总")
        print("=" * 50)
        print(f"  总处理: {self.st['n']}")
        print(f"  成功提交: {self.st['sub']}")
        print(f"  跳过: {self.st['skip']}")
        print("=" * 50)
        input("\n按回车退出...")


# ==================== 入口 ====================
if __name__ == "__main__":
    bot = Bot()

    print("请选择模式：")
    print("  1. 单练习模式 —— 只完成当前页面列出的练习")
    print("  2. 自动扫描模式 —— 从课程主页扫描所有未完成练习并逐个完成")
    choice = input(">>> 输入 1 或 2: ").strip()

    if choice == "2":
        bot.run_auto()
    else:
        bot.run()
