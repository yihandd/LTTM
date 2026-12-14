# Optional convenience entry point. Every panel script also runs independently.
args <- commandArgs(trailingOnly=FALSE)
a <- grep("^--file=",args,value=TRUE)
frames <- sys.frames()
ofiles <- Filter(function(x) !is.null(x), lapply(frames,function(f) f$ofile))
root <- if(length(ofiles)) dirname(normalizePath(tail(ofiles,1)[[1]])) else if(length(a)) dirname(normalizePath(sub("^--file=","",a[1]))) else getwd()
for(letter in LETTERS[1:5]) source(file.path(root,paste0("Figure6_",letter,".R")),local=new.env(),encoding="UTF-8")
