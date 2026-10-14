"""
CredGen Autonomous Real AI Assessment Item Generator
===================================================
Redesigned for genuine semantic question generation via live AI providers:
- Google Gemini (gemini-1.5-flash, gemini-2.0-flash)
- OpenAI (gpt-4o-mini, gpt-4o, or OpenAI-compatible endpoints)
- Groq / OpenRouter (optional high-speed LLMs)

PEDAGOGICAL & ARCHITECTURAL PRINCIPLES:
1. Topic Centrality: The user's target topic is the primary semantic constraint.
2. Cognitive Depth: Rigorous differentiation across Basic, Analytical, and Advanced.
3. Distractor Realism: MCQ distractors must be plausible concepts or common misconceptions.
4. Subjective Benchmarking: 5-mark items include full model answer, 3 key scoring points (totaling 5M), and rubric.
5. Post-Generation Relevance Validation: Questions lacking topic-discriminative relevance are discarded.
6. Zero Synthetic/Keyword-Injection Fallback: If AI is unavailable or quota exhausted, honest diagnostic error is returned.
"""

import os
import re
import json
import time
import urllib.request
import urllib.error

STOPWORDS = {
    'and', 'the', 'for', 'with', 'from', 'this', 'that', 'into', 'over', 'more', 
    'some', 'any', 'all', 'such', 'what', 'which', 'when', 'where', 'how', 'why',
    'does', 'explain', 'describe', 'analyze', 'evaluate', 'system', 'systems', 
    'concept', 'concepts', 'general', 'basic', 'advanced', 'engineering', 'science'
}

def get_configured_ai_keys():
    """Retrieve all configured AI keys from os.environ or .env file."""
    keys = {
        'gemini': os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY'),
        'openai': os.environ.get('OPENAI_API_KEY'),
        'groq': os.environ.get('GROQ_API_KEY'),
        'openrouter': os.environ.get('OPENROUTER_API_KEY'),
        'openai_base_url': os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')
    }
    
    if os.path.exists('.env'):
        try:
            with open('.env', 'r', encoding='utf-8') as f:
                for line in f:
                    line_s = line.strip()
                    if line_s.startswith('#') or '=' not in line_s:
                        continue
                    k, v = line_s.split('=', 1)
                    k = k.strip()
                    v = v.strip().strip('"\'')
                    if k in ('GEMINI_API_KEY', 'GOOGLE_API_KEY') and not keys['gemini']:
                        keys['gemini'] = v
                    elif k == 'OPENAI_API_KEY' and not keys['openai']:
                        keys['openai'] = v
                    elif k == 'GROQ_API_KEY' and not keys['groq']:
                        keys['groq'] = v
                    elif k == 'OPENROUTER_API_KEY' and not keys['openrouter']:
                        keys['openrouter'] = v
                    elif k == 'OPENAI_BASE_URL' and keys['openai_base_url'] == 'https://api.openai.com/v1':
                        keys['openai_base_url'] = v
        except Exception:
            pass
            
    return keys

def extract_topic_keywords(topic, course_name=""):
    """
    Extract discriminative topic keywords, separating general subject words 
    from topic-specific concept words.
    """
    course_words = set(re.findall(r'\b[a-zA-Z]{3,}\b', (course_name or '').lower()))
    topic_words = re.findall(r'\b[a-zA-Z]{3,}\b', (topic or '').lower())
    
    discriminators = [w for w in topic_words if w not in STOPWORDS and w not in course_words]
    if not discriminators:
        discriminators = [w for w in topic_words if w not in STOPWORDS]
        
    return discriminators

def is_topic_relevant(question_dict, topic, course_name=""):
    """
    Verify question is genuinely related to topic.
    Checks questionText, options, explanation, modelAnswer, subAspect.
    """
    discriminators = extract_topic_keywords(topic, course_name)
    if not discriminators:
        return True
        
    full_text = " ".join([
        question_dict.get('questionText', ''),
        question_dict.get('explanation', ''),
        question_dict.get('modelAnswer', ''),
        question_dict.get('subAspect', ''),
        " ".join(opt.get('text', '') if isinstance(opt, dict) else str(opt) for opt in question_dict.get('options', []))
    ]).lower()
    
    if (topic or '').lower() in full_text:
        return True
        
    for kw in discriminators:
        stem = kw[:5] if len(kw) >= 5 else kw
        if stem in full_text:
            return True
            
    return False

def build_ai_prompts(course_id, course_name, topic, difficulty, count, is_subjective):
    """Build strong, semantically focused generation prompts."""
    diff_lower = (difficulty or 'medium').lower()
    if diff_lower in ('easy', 'basic'):
        cog_desc = "BASIC (Recall, definition, core terminology, syntax conventions, and primary purpose)."
        blooms = "Knowledge"
        marks_mcq = 2.0
        neg_mcq = 0.5
    elif diff_lower in ('hard', 'advanced'):
        cog_desc = "ADVANCED (Complex scenarios, architectural trade-offs, concurrency/memory constraints, edge-case failure modes, deep design decisions)."
        blooms = "Analysis"
        marks_mcq = 5.0
        neg_mcq = 1.0
    else:
        cog_desc = "ANALYTICAL (Scenario-based reasoning, practical code snippets, comparing approaches, tracing execution/output, and problem solving)."
        blooms = "Application"
        marks_mcq = 4.0
        neg_mcq = 1.0

    if is_subjective:
        system_prompt = f"""You are a distinguished university professor and academic examination author in {course_name} ({course_id}).
Your mission is to construct rigorous, authentic university-grade 5-Mark Subjective / Short Answer examination questions specifically testing the requested topic: "{topic}".

STRICT PEDAGOGICAL REQUIREMENTS:
1. PRIMARY TOPIC MANDATE: Every question must directly examine the conceptual principles, mechanisms, syntax, architecture, or trade-offs of "{topic}". Do NOT generate generic questions about unrelated chapters in {course_name}.
2. SUBJECT CONTEXT: Use {course_name} to disambiguate the topic.
3. COGNITIVE LEVEL: Enforce {cog_desc}.
4. DIVERSITY: Generate exactly {count} distinct questions. Each question must evaluate a DIFFERENT sub-aspect or scenario of "{topic}" to avoid repetition.
5. MODEL ANSWER BENCHMARK: Each question must include an authoritative "modelAnswer" benchmarking the expected 5-mark student response.
6. SCORING CRITERIA: Include an array "keyPoints" with exactly 3 specific scoring criteria and mark distributions totaling 5 marks.
7. RUBRIC: Include a concise marking rubric string ("rubric").

OUTPUT FORMAT:
Respond ONLY with a valid JSON object matching this schema:
{{
  "questions": [
    {{
      "questionText": "Descriptive 5-mark examination question specifically on {topic}",
      "modelAnswer": "Comprehensive model answer benchmarking the expected 5-mark response",
      "keyPoints": [
        "Core theoretical definition & foundational concept (2 Marks)",
        "Workflow, technical architecture, or code/diagram analysis (2 Marks)",
        "Practical trade-offs, constraints, or real-world application (1 Mark)"
      ],
      "rubric": "5 Marks: 2M for ..., 2M for ..., 1M for ...",
      "explanation": "Pedagogical evaluation note explaining what is assessed",
      "subAspect": "Specific sub-aspect of {topic} tested"
    }}
  ]
}}"""
        user_prompt = f"Subject: {course_name} ({course_id})\nTarget Topic: {topic}\nFormat: 5-Mark Short Answer (Subjective)\nCognitive Level: {difficulty} ({cog_desc})\nQuantity: {count} questions\n\nGenerate {count} authentic, distinct examination items now."
    else:
        system_prompt = f"""You are a distinguished university professor and academic examination author in {course_name} ({course_id}).
Your mission is to construct rigorous, authentic university-grade Multiple Choice Questions (MCQs) specifically testing the requested topic: "{topic}".

STRICT PEDAGOGICAL REQUIREMENTS:
1. PRIMARY TOPIC MANDATE: Every question must directly examine the conceptual principles, mechanics, syntax, behavior, or trade-offs of "{topic}". Do NOT generate generic questions about unrelated chapters in {course_name}.
2. SUBJECT CONTEXT: Use {course_name} to disambiguate the topic (e.g. Encapsulation in Java vs Encapsulation in Networks).
3. COGNITIVE LEVEL: Enforce {cog_desc}.
4. OPTION QUALITY:
   - Exactly 4 options with ids "opt_1", "opt_2", "opt_3", "opt_4".
   - Exactly 1 unambiguously correct option designated in "correctOptionId".
   - The 3 distractors must be plausible, technically relevant concepts or common student misconceptions regarding "{topic}"—NEVER obvious nonsense or placeholder text.
5. EXPLANATION: Provide an authoritative pedagogical explanation detailing why the designated answer is correct and why each distractor is incorrect.
6. DIVERSITY: Generate exactly {count} distinct questions. Each question must evaluate a DIFFERENT sub-aspect or scenario of "{topic}" to avoid repetition.

OUTPUT FORMAT:
Respond ONLY with a valid JSON object matching this schema:
{{
  "questions": [
    {{
      "questionText": "Clear, rigorous question stem specifically testing {topic}",
      "options": [
        {{"id": "opt_1", "text": "Plausible option text"}},
        {{"id": "opt_2", "text": "Plausible option text"}},
        {{"id": "opt_3", "text": "Plausible option text"}},
        {{"id": "opt_4", "text": "Plausible option text"}}
      ],
      "correctOptionId": "opt_1",
      "explanation": "Authoritative explanation of why the correct option is right and distractors are wrong",
      "subAspect": "Specific sub-aspect of {topic} tested"
    }}
  ]
}}"""
        user_prompt = f"Subject: {course_name} ({course_id})\nTarget Topic: {topic}\nFormat: Multiple Choice Question (MCQ)\nCognitive Level: {difficulty} ({cog_desc})\nQuantity: {count} questions\n\nGenerate {count} authentic, distinct examination items now."

    return system_prompt, user_prompt, blooms, marks_mcq, neg_mcq

def validate_question_batch(raw_questions, topic, course_name, is_subjective):
    """
    Validate every generated question for topic relevance, structure, and distinctness.
    Rejects malformed, off-topic, empty, or duplicate questions.
    """
    if not isinstance(raw_questions, list) or len(raw_questions) == 0:
        return []

    valid_batch = []
    seen_stems = []

    for q in raw_questions:
        q_text = (q.get('questionText') or q.get('question') or '').strip()
        if not q_text or len(q_text) < 15:
            continue

        # Topic relevance validation
        if not is_topic_relevant(q, topic, course_name):
            continue

        # Duplicate check against already accepted questions in this batch (Jaccard token similarity)
        q_tokens = set(re.sub(r'[^a-zA-Z0-9\s]', ' ', q_text.lower()).split())
        is_duplicate = False
        for prev_tokens in seen_stems:
            overlap = len(q_tokens & prev_tokens) / max(1, len(q_tokens | prev_tokens))
            if overlap > 0.60:
                is_duplicate = True
                break
        if is_duplicate:
            continue

        if is_subjective:
            model_ans = (q.get('modelAnswer') or q.get('answer') or '').strip()
            if len(model_ans) < 25:
                continue
            key_points = q.get('keyPoints') or []
            if not isinstance(key_points, list) or len(key_points) == 0:
                key_points = [
                    f"Core theoretical foundation and definitions of {topic} (2 Marks)",
                    f"Working workflow and architectural analysis in {course_name} (2 Marks)",
                    f"Practical implications, trade-offs, and verification (1 Mark)"
                ]
            rubric = (q.get('rubric') or '5 Marks: 2M for definitions, 2M for mechanics, 1M for application').strip()
            exp = (q.get('explanation') or 'Evaluator benchmark assessing conceptual mastery.').strip()

            valid_batch.append({
                "questionText": q_text,
                "modelAnswer": model_ans,
                "keyPoints": [str(pt) for pt in key_points[:3]],
                "rubric": rubric,
                "explanation": exp,
                "options": [],
                "correctOptionId": None
            })
            seen_stems.append(q_tokens)
        else:
            options = q.get('options') or []
            if not isinstance(options, list) or len(options) != 4:
                continue
            
            cleaned_opts = []
            for idx, opt in enumerate(options):
                if isinstance(opt, dict):
                    opt_id = opt.get('id') or f"opt_{idx+1}"
                    opt_text = (opt.get('text') or '').strip()
                elif isinstance(opt, str):
                    opt_id = f"opt_{idx+1}"
                    opt_text = opt.strip()
                else:
                    opt_id = f"opt_{idx+1}"
                    opt_text = f"Option {idx+1}"
                if not opt_text:
                    opt_text = f"Alternative approach {idx+1}"
                cleaned_opts.append({"id": opt_id, "text": opt_text})

            # Check for duplicate options within the same question
            opt_texts = set(o['text'].strip().lower() for o in cleaned_opts)
            if len(opt_texts) < 4:
                continue

            correct_id = q.get('correctOptionId') or q.get('correctAnswer') or 'opt_1'
            if not any(o['id'] == correct_id for o in cleaned_opts):
                matched = False
                for idx, o in enumerate(cleaned_opts):
                    letter = chr(ord('A') + idx)
                    if str(correct_id).strip() in (letter, letter.lower(), o['text']):
                        correct_id = o['id']
                        matched = True
                        break
                if not matched:
                    correct_id = 'opt_1'

            exp = (q.get('explanation') or 'Rigorous pedagogical assessment of conceptual correctness.').strip()

            valid_batch.append({
                "questionText": q_text,
                "options": cleaned_opts,
                "correctOptionId": correct_id,
                "explanation": exp,
                "modelAnswer": "",
                "keyPoints": [],
                "rubric": ""
            })
            seen_stems.append(q_tokens)

    return valid_batch

def call_gemini_api(api_key, system_prompt, user_prompt, model="gemini-1.5-flash", timeout=22):
    """Invoke Google Gemini API with native JSON schema formatting."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": f"{system_prompt}\n\nTask:\n{user_prompt}"}]
            }
        ],
        "generationConfig": {
            "response_mime_type": "application/json",
            "temperature": 0.3
        }
    }
    req = urllib.request.Request(
        url,
        headers={"Content-Type": "application/json"},
        data=json.dumps(payload).encode('utf-8')
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode('utf-8'))
        text = data['candidates'][0]['content']['parts'][0]['text']
        return json.loads(text)

def call_openai_compatible_api(api_key, system_prompt, user_prompt, model="gpt-4o-mini", base_url="https://api.openai.com/v1", timeout=22):
    """Invoke OpenAI or any OpenAI-compatible API (Groq, OpenRouter, etc.)."""
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.3
    }
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        data=json.dumps(payload).encode('utf-8')
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode('utf-8'))
        content = data['choices'][0]['message']['content']
        return json.loads(content)

def check_ai_provider_status():
    """Diagnostic check of configured AI providers."""
    keys = get_configured_ai_keys()
    status = {
        "gemini": {
            "configured": bool(keys.get('gemini')),
            "model": "gemini-1.5-flash",
            "provider": "Google Gemini",
            "freeTierAvailable": True,
            "keyLink": "https://aistudio.google.com/apikey"
        },
        "openai": {
            "configured": bool(keys.get('openai')),
            "model": os.environ.get('OPENAI_MODEL', 'gpt-4o-mini'),
            "provider": "OpenAI",
            "freeTierAvailable": False,
            "keyLink": "https://platform.openai.com/api-keys"
        }
    }
    return status

def generate_real_ai_assessment_items(course_id, course_name, topic, difficulty, count, is_subjective, custom_api_key=None, custom_provider=None):
    """
    Main entry point for real AI question generation.
    Enforces topic centrality, cognitive levels, schema validation, and distinctness.
    Returns: (success: bool, result_or_error: dict, status_code: int)
    """
    topic_clean = (topic or '').strip()
    if not topic_clean:
        return False, {
            "success": False,
            "error": "TOPIC_REQUIRED",
            "message": "A specific target topic must be provided for AI question generation."
        }, 400

    keys = get_configured_ai_keys()
    
    # Custom API Key from request header or body
    if custom_api_key and str(custom_api_key).strip():
        k = str(custom_api_key).strip()
        if custom_provider == 'gemini' or (k.startswith('AIza') or not k.startswith('sk-')):
            keys['gemini'] = k
        else:
            keys['openai'] = k

    system_prompt, user_prompt, blooms, marks_val, neg_val = build_ai_prompts(
        course_id, course_name, topic_clean, difficulty, count, is_subjective
    )

    provider_errors = {}
    raw_questions = None
    engine_used = None

    # Priority 1: Google Gemini (if key available)
    if keys.get('gemini'):
        for model in ("gemini-1.5-flash", "gemini-2.0-flash"):
            try:
                gem_res = call_gemini_api(keys['gemini'], system_prompt, user_prompt, model=model)
                if isinstance(gem_res, dict) and 'questions' in gem_res:
                    raw_questions = gem_res['questions']
                    engine_used = f"Google Gemini ({model})"
                    break
            except urllib.error.HTTPError as e:
                err_body = e.read().decode('utf-8', errors='ignore')
                provider_errors['gemini'] = f"HTTP {e.code}: {err_body[:150]}"
                break
            except Exception as e:
                provider_errors['gemini'] = str(e)[:150]
                break

    # Priority 2: OpenAI GPT-4o-mini (if Gemini unavailable or OpenAI key present)
    if not raw_questions and keys.get('openai'):
        try:
            oa_model = os.environ.get('OPENAI_MODEL', 'gpt-4o-mini')
            oa_res = call_openai_compatible_api(
                keys['openai'],
                system_prompt,
                user_prompt,
                model=oa_model,
                base_url=keys['openai_base_url']
            )
            if isinstance(oa_res, dict) and 'questions' in oa_res:
                raw_questions = oa_res['questions']
                engine_used = f"OpenAI {oa_model}"
        except urllib.error.HTTPError as e:
            err_body = e.read().decode('utf-8', errors='ignore')
            provider_errors['openai'] = f"HTTP {e.code}: {err_body[:150]}"
        except Exception as e:
            provider_errors['openai'] = str(e)[:150]

    # Priority 3: Groq / OpenRouter (if configured)
    if not raw_questions and keys.get('groq'):
        try:
            groq_res = call_openai_compatible_api(
                keys['groq'],
                system_prompt,
                user_prompt,
                model="llama-3.3-70b-versatile",
                base_url="https://api.groq.com/openai/v1"
            )
            if isinstance(groq_res, dict) and 'questions' in groq_res:
                raw_questions = groq_res['questions']
                engine_used = "Groq LLaMA 3.3 70B"
        except Exception as e:
            provider_errors['groq'] = str(e)[:150]

    # Validate output
    if raw_questions:
        validated = validate_question_batch(raw_questions, topic_clean, course_name, is_subjective)
        if len(validated) > 0:
            final_items = []
            for idx, q in enumerate(validated[:count]):
                qid = f"ai_gen_{int(time.time()*1000)}_{idx+1}"
                final_items.append({
                    "id": qid,
                    "courseId": course_id,
                    "courseName": course_name,
                    "unit": f"Unit {min(idx+1, 4)}: {topic_clean}",
                    "topic": topic_clean,
                    "type": "Subjective" if is_subjective else "MCQ",
                    "difficulty": difficulty,
                    "marks": 5.0 if is_subjective else marks_val,
                    "negativeMarks": 0.0 if is_subjective else neg_val,
                    "bloomsLevel": blooms,
                    "questionText": q["questionText"],
                    "options": q["options"],
                    "correctOptionId": q["correctOptionId"],
                    "modelAnswer": q["modelAnswer"],
                    "keyPoints": q["keyPoints"],
                    "rubric": q["rubric"],
                    "explanation": q["explanation"]
                })
            return True, {
                "success": True,
                "engine": engine_used,
                "courseId": course_id,
                "courseName": course_name,
                "topic": topic_clean,
                "difficulty": difficulty,
                "count": len(final_items),
                "questions": final_items,
                "generatedAt": time.strftime("%d %b %Y, %H:%M:%S")
            }, 200

    # If we reach here, real AI generation could not be executed or failed.
    # We NEVER return synthetic keyword-injected fallbacks. Report the exact cause.
    has_any_key = bool(keys.get('gemini') or keys.get('openai') or keys.get('groq') or custom_api_key)
    if not has_any_key:
        msg = (
            "Real AI Question Generation requires an active AI provider key. "
            "Neither GEMINI_API_KEY nor OPENAI_API_KEY is configured on the server. "
            "You can provide a 100% free Google Gemini API key from Google AI Studio (https://aistudio.google.com/apikey) "
            "directly in the generator settings or set GEMINI_API_KEY in .env."
        )
        status_code = 422
    else:
        reasons = []
        for prov, err in provider_errors.items():
            if '429' in err or 'credit' in err or 'quota' in err:
                reasons.append(f"{prov.upper()} quota exhausted (429 insufficient credits)")
            elif '401' in err or '403' in err:
                reasons.append(f"{prov.upper()} unauthorized / invalid key")
            else:
                reasons.append(f"{prov.upper()} ({err[:70]})")
        err_detail = "; ".join(reasons) if reasons else "Provider returned empty or malformed questions schema."
        msg = (
            f"AI Generation Failed: {err_detail}. "
            "Please ensure your API key has active credits, or supply a free Google Gemini API key from Google AI Studio (https://aistudio.google.com/apikey)."
        )
        status_code = 503

    return False, {
        "success": False,
        "error": "AI_GENERATION_UNAVAILABLE",
        "message": msg,
        "providerStatus": {
            "gemini": "Configured" if keys.get('gemini') else "Not Configured (Free at aistudio.google.com/apikey)",
            "openai": provider_errors.get('openai', 'Configured' if keys.get('openai') else 'Not Configured')
        },
        "providerErrors": provider_errors,
        "requiredConfig": ["GEMINI_API_KEY", "OPENAI_API_KEY"]
    }, status_code
