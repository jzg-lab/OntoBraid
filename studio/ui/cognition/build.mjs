// The interactive sample is served by OntoBraid Studio only.
import {build} from "esbuild";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
process.chdir(fileURLToPath(new URL("..",import.meta.url)));
const read=p=>readFile(p,"utf8");
const [shell,css,credits]=await Promise.all([
  read("cognition/index.html"),read("cognition/style.css"),
  Promise.all(["three","lucide"].map(name=>read("node_modules/"+name+"/LICENSE")))
]);
const bundle=await build({absWorkingDir:process.cwd(),entryPoints:["cognition/app.js"],bundle:true,minify:true,write:false,
  target:"es2022",format:"iife",legalComments:"inline",banner:{js:"/*!\n"+credits.join("\n")+"\n*/"}});
const js=bundle.outputFiles[0].text.replace(/<\/script/gi,"<\\/script");
await mkdir("concept-dist",{recursive:true});
const html=shell.replace("<!--style-->",()=>"<style>"+css+"</style>")
  .replace("<!--app-->",()=>"<script>"+js+"</script>");
await writeFile("concept-dist/cognition.html",html);
console.log("Built local workspace",Buffer.byteLength(html),"bytes");
