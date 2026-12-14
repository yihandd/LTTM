# Figure 6: independent base-R script; no third-party packages needed.
# RStudio: source("D:/your-folder/Figure6_E.R", encoding="UTF-8")
# Terminal: Rscript Figure6_E.R
# Keep the adjacent data/ folder. Output: output/Figure6_E.png and .pdf.

script_dir <- function() {
  frames <- sys.frames()
  ofiles <- lapply(frames, function(f) f$ofile)
  ofiles <- Filter(function(x) !is.null(x) && length(x) == 1L, ofiles)
  if (length(ofiles)) return(dirname(normalizePath(tail(ofiles, 1)[[1]], mustWork=TRUE)))
  args <- commandArgs(trailingOnly=FALSE)
  a <- grep("^--file=", args, value=TRUE)
  if (length(a)) return(dirname(normalizePath(sub("^--file=", "", a[1]), mustWork=TRUE)))
  # If using RStudio's Run / Ctrl+Enter, set working directory to this script folder.
  if (dir.exists(file.path(getwd(), "data"))) return(getwd())
  stop("Cannot locate data/. Use source(full_script_path) or setwd(script_folder).")
}
ROOT <- script_dir()
read_data <- function(name) {
  p <- file.path(ROOT, "data", name)
  if (!file.exists(p)) stop("Missing data file: ", p)
  read.csv(p, fileEncoding="UTF-8-BOM", check.names=FALSE, stringsAsFactors=FALSE)
}
BLUE <- "#377BA8"; GREEN <- "#608F46"
MODEL_ORDER <- c("YOLOv8n", "YOLOv8s", "YOLOv8m", "YOLO11n", "YOLO11s", "YOLO11m",
                 "YOLO26n", "YOLO26s", "YOLO26m")
setup <- function(mar=c(4.8, 5.0, 3.2, 1.0)) {
  par(mar=mar, mgp=c(2.9, 0.8, 0), las=1, tcl=-0.25, bty="l", family="sans",
      cex=0.92, cex.axis=0.9, cex.lab=0.95, cex.main=1.03)
}
save_panel <- function(draw, name, width=6.0, height=5.0, dpi=600) {
  out <- file.path(ROOT, "output"); dir.create(out, showWarnings=FALSE)
  render <- function(open_device) {
    open_device()
    on.exit(dev.off(), add=TRUE)
    draw()
  }
  render(function() png(file.path(out, paste0(name, ".png")),
                        width=width, height=height, units="in", res=dpi, bg="white"))
  render(function() pdf(file.path(out, paste0(name, ".pdf")),
                        width=width, height=height, family="Helvetica", useDingbats=FALSE))
  message("Saved: ", file.path(out, paste0(name, ".png")), " and PDF")
  if (interactive()) draw()
}


d <- read_data("E.csv")
s <- read_data("E_stats.csv")
GROUPS <- c("ImageJ", MODEL_ORDER)
N_EXPECT <- 80L
stopifnot(nrow(d)==N_EXPECT, identical(names(d), c("leaf", GROUPS)))
stopifnot(!anyDuplicated(d$leaf), nrow(s)==10L, identical(s$group,GROUPS))
fill <- c("#858585",rep("#4B82B6",3),rep("#73A061",3),rep("#C66A61",3))
edge <- c("#454545",rep("#2868A5",3),rep("#548A40",3),rep("#AD443B",3))
ticks <- c("ImageJ","v8n","v8s","v8m","11n","11s","11m","26n","26s","26m")
# Preserve linear-interpolation quartiles (R type=7) and explicit 1.5-IQR whiskers.
box_stats <- matrix(NA_real_, nrow=5, ncol=10)
out_x <- numeric(0); out_y <- numeric(0)
for(i in seq_along(GROUPS)) {
  v <- d[[GROUPS[i]]]
  stopifnot(length(v)==N_EXPECT, all(is.finite(v)), all(v>0))
  q <- quantile(v,c(.25,.5,.75),type=7,names=FALSE)
  iqr <- q[3]-q[1]
  inside <- v[v>=q[1]-1.5*iqr & v<=q[3]+1.5*iqr]
  stat <- c(min(inside),q[1],q[2],q[3],max(inside))
  saved <- as.numeric(unlist(s[i,c("lower_whisker","Q1","median","Q3","upper_whisker")],use.names=FALSE))
  stopifnot(max(abs(stat-saved))<1e-8)
  box_stats[,i] <- stat
  o <- v[v<stat[1] | v>stat[5]]
  out_x <- c(out_x,rep(i,length(o)));out_y <- c(out_y,o)
}
bx <- list(stats=box_stats,n=rep(N_EXPECT,10),conf=matrix(NA_real_,2,10),
           out=numeric(0),group=integer(0),names=ticks)
# Use figure axis limits when all observations fit; expand if necessary, never clip.
values <- as.numeric(as.matrix(d[GROUPS]))
YLIM <- c(140,260)
if(min(values)<YLIM[1] || max(values)>YLIM[2]) {
  span <- diff(range(values));YLIM <- range(c(YLIM,range(values)+c(-1,1)*span*.05))
}
draw_E <- function() {
  setup(mar=c(7.3,5.1,3.1,1.0))
  bxp(bx,outline=FALSE,show.names=FALSE,ylim=YLIM,xlim=c(.35,10.65),
      boxfill=fill,boxcol=edge,whiskcol=edge,staplecol=edge,medcol="#202020",boxwex=.62,
      ylab=expression(Thickness~(mu*m)), main="E  Total thickness")
  axis(1,at=1:10,labels=ticks,las=2,cex.axis=.85)
  # Only beyond-whisker observations are drawn. Use each point's OWN group colour.
  if(length(out_y)) points(out_x,out_y,pch=16,col=edge[out_x],cex=.55)
  legend("bottom",inset=c(0,-.32),xpd=NA,horiz=TRUE,bty="n",cex=.75,
         legend=c("ImageJ","YOLOv8","YOLO11","YOLO26"),
         fill=c("#858585","#4B82B6","#73A061","#C66A61"),border=NA)
}
save_panel(draw_E,"Figure6_E",width=7.0,height=5.2,dpi=600)
message("Study dataset: 680 images; n=80 leaf means in each group.")
# Distributions are descriptive. They are not paired agreement tests or repeated runs.
