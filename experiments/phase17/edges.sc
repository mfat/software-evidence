@main def extract(input: String, output: String) = {
  importCpg(input)
  val out = new java.io.PrintWriter(output)
  try {
    cpg.method.isExternal(false).foreach { m =>
      val file = new java.io.File(m.filename).getName
      out.println(s"$file\t${m.lineNumber.getOrElse(0)}\t0")
      if (m.name != "<module>" && !m.name.startsWith("<lambda")) m.call.callee.isExternal(false).filter(_.filename == m.filename).foreach { dst =>
        out.println(s"$file\t${m.lineNumber.getOrElse(0)}\t${dst.lineNumber.getOrElse(0)}")
      }
    }
  } finally { out.close() }
}
