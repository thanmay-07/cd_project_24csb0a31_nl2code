import re

def create_mixed_latex():
    # Read the original LaTeX file (which contains your Gap Analysis and Literature correctly)
    try:
        with open('pbl_report_final.tex', 'r', encoding='utf-8') as f:
            latex_content = f.read()
    except Exception as e:
        print(f"Error reading tex file: {e}")
        return
        
    # 1. Set font to sans-serif globally
    if '\\renewcommand{\\familydefault}{\\sfdefault}' not in latex_content:
        latex_content = latex_content.replace("\\begin{document}", "\\renewcommand{\\familydefault}{\\sfdefault}\n\\begin{document}")
        
    # Read the methodology markdown artifact that we generated earlier
    try:
        with open(r'C:\Users\Welcome\.gemini\antigravity\brain\a38323c5-7180-4bec-aca6-cfc54d904fe4\pipeline_methodology.md', 'r', encoding='utf-8') as f:
            md_content = f.read()
    except Exception as e:
        print(f"Error reading markdown artifact: {e}")
        return

    # 2. Translate Markdown styling into LaTeX commands
    # Convert '### Stage X:' to '\subsection{Stage X:}'
    md_content = re.sub(r'### (.*?)\n', r'\\subsection{\1}\n', md_content)
    
    # Bold formatting
    md_content = md_content.replace('**Explanation:**', '\\textbf{Explanation:}')
    md_content = md_content.replace('**Pseudocode:**', '\\textbf{Pseudocode:}')
    
    # Inline code ticks `code` to \texttt{code} (Basic heuristic)
    md_content = re.sub(r'`([^`\n]+)`', r'\\texttt{\1}', md_content)
    
    # Convert Python Markdown codeblocks to LaTeX syntax highlighting blocks (lstlisting)
    md_content = re.sub(r'```python\s*(.*?)\s*```', r'\\begin{lstlisting}[language=Python]\n\1\n\\end{lstlisting}', md_content, flags=re.DOTALL)
    
    # Fix the title of section 6 to match LaTeX style
    md_content = md_content.replace('# Realization of Solution (Methodology)', '\\section{Realization of Solution (Methodology)}')

    # 3. Splice this updated section into the original LaTeX document
    start_tag = r"%% ─── 6. Realization of Solution ─────────────────────────────────────────────"
    end_tag = r"%% ─── 7. Validation, Performance, and Analytics Evaluation ───────────────────────"
    
    start_idx = latex_content.find(start_tag)
    end_idx = latex_content.find(end_tag)
    
    if start_idx != -1 and end_idx != -1:
        # Reconstruct the document with the injected new section 6
        new_latex = latex_content[:start_idx] + \
                    start_tag + "\n" + md_content + "\n\n" + \
                    latex_content[end_idx:]
                    
        with open('pbl_report_mixed.tex', 'w', encoding='utf-8') as out:
            out.write(new_latex)
        print("Successfully generated 'pbl_report_mixed.tex'!")
    else:
        print("Error: Could not locate Section 6 markers in the original LaTeX file.")

if __name__ == '__main__':
    create_mixed_latex()
