def markdown(title, sections):
    return "# "+title+"\n\n"+"\n\n".join("## "+s["heading"]+"\n\n"+s["body"] for s in sections)
