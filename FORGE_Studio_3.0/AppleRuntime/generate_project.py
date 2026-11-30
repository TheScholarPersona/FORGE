"""Reproducibly generate the checked-in Xcode project (no XcodeGen dependency)."""
from pathlib import Path
import hashlib
root=Path(__file__).resolve().parent
p=root/'FORGE.xcodeproj';p.mkdir(exist_ok=True)
def ident(name):return hashlib.sha256(name.encode()).hexdigest()[:24].upper()
def q(s):return '"'+str(s).replace('\\','\\\\').replace('"','\\"')+'"'
def arr(xs):return '('+','.join(xs)+',)' if xs else '()'
objs={}
def obj(object_name,isa,**kwargs):
 i=ident(object_name);assert i not in objs;objs[i]='{ isa = '+isa+'; '+''.join(f'{k} = {v}; ' for k,v in kwargs.items())+'}';return i
def cfg(name,settings):return obj('cfg:'+name,'XCBuildConfiguration',buildSettings='{ '+''.join(f'{k} = {v}; ' for k,v in settings.items())+'}',name=q(name.rsplit(':',1)[-1]))
def configs(name,settings):
 cs=[cfg(name+':Debug',{**settings,'SWIFT_OPTIMIZATION_LEVEL':q('-Onone'),'DEBUG_INFORMATION_FORMAT':q('dwarf')}),cfg(name+':Release',{**settings,'SWIFT_OPTIMIZATION_LEVEL':q('-O'),'DEBUG_INFORMATION_FORMAT':q('dwarf-with-dsym')})];return obj('cfglist:'+name,'XCConfigurationList',buildConfigurations=arr(cs),defaultConfigurationIsVisible='0',defaultConfigurationName='Release')
sources=sorted(x.name for x in (root/'Sources').glob('*.swift'))
refs={n:obj('ref:'+n,'PBXFileReference',lastKnownFileType='sourcecode.swift',path=q(n),sourceTree=q('<group>')) for n in sources}
html=obj('ref:html','PBXFileReference',lastKnownFileType='text.html',path=q('FORGE.html'),sourceTree=q('<group>'))
info=obj('ref:info','PBXFileReference',lastKnownFileType='text.plist.xml',path=q('Info.plist'),sourceTree=q('<group>'))
ent=obj('ref:ent','PBXFileReference',lastKnownFileType='text.plist.entitlements',path=q('macOS.entitlements'),sourceTree=q('<group>'))
sql=obj('ref:sqlite','PBXFileReference',lastKnownFileType='sourcecode.text-based-dylib-definition',name=q('libsqlite3.tbd'),path=q('usr/lib/libsqlite3.tbd'),sourceTree='SDKROOT')
sg=obj('group:sources','PBXGroup',children=arr(list(refs.values())),path=q('Sources'),sourceTree=q('<group>'))
rg=obj('group:resources','PBXGroup',children=arr([html]),path=q('Resources'),sourceTree=q('<group>'))
fg=obj('group:frameworks','PBXGroup',children=arr([sql]),name=q('Frameworks'),sourceTree=q('<group>'))
targets=[];products=[]
for platform in ['macOS','iOS']:
 name='FORGE-'+platform
 product=obj('product:'+name,'PBXFileReference',explicitFileType='wrapper.application',includeInIndex='0',path=q(name+'.app'),sourceTree='BUILT_PRODUCTS_DIR');products.append(product)
 sfiles=[obj('build:'+name+':'+n,'PBXBuildFile',fileRef=ref) for n,ref in refs.items()]
 res=obj('build:'+name+':html','PBXBuildFile',fileRef=html);link=obj('build:'+name+':sqlite','PBXBuildFile',fileRef=sql)
 phases=[obj('phase:'+name+':sources','PBXSourcesBuildPhase',buildActionMask='2147483647',files=arr(sfiles),runOnlyForDeploymentPostprocessing='0'),obj('phase:'+name+':frameworks','PBXFrameworksBuildPhase',buildActionMask='2147483647',files=arr([link]),runOnlyForDeploymentPostprocessing='0'),obj('phase:'+name+':resources','PBXResourcesBuildPhase',buildActionMask='2147483647',files=arr([res]),runOnlyForDeploymentPostprocessing='0')]
 settings={'PRODUCT_NAME':q(name),'PRODUCT_BUNDLE_IDENTIFIER':q('local.forge.studio.'+platform.lower()),'INFOPLIST_FILE':q('Info.plist'),'GENERATE_INFOPLIST_FILE':'NO','SWIFT_VERSION':'5.0','CODE_SIGN_STYLE':'Automatic','CURRENT_PROJECT_VERSION':'30','MARKETING_VERSION':'3.0','ENABLE_HARDENED_RUNTIME':'YES' if platform=='macOS' else 'NO','LD_RUNPATH_SEARCH_PATHS':q('$(inherited) @executable_path/Frameworks' if platform=='iOS' else '$(inherited) @executable_path/../Frameworks')}
 if platform=='macOS':settings.update({'SDKROOT':'macosx','SUPPORTED_PLATFORMS':'macosx','MACOSX_DEPLOYMENT_TARGET':'13.0','CODE_SIGN_ENTITLEMENTS':q('macOS.entitlements')})
 else:settings.update({'SDKROOT':'iphoneos','SUPPORTED_PLATFORMS':q('iphoneos iphonesimulator'),'IPHONEOS_DEPLOYMENT_TARGET':'16.0','TARGETED_DEVICE_FAMILY':q('1,2'),'SUPPORTS_MACCATALYST':'NO'})
 conf=configs(name,settings)
 t=obj('target:'+name,'PBXNativeTarget',buildConfigurationList=conf,buildPhases=arr(phases),buildRules=arr([]),dependencies=arr([]),name=q(name),productName=q(name),productReference=product,productType=q('com.apple.product-type.application'));targets.append(t)
 scheme=p/'xcshareddata'/'xcschemes';scheme.mkdir(parents=True,exist_ok=True)
 (scheme/(name+'.xcscheme')).write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion="1600" version="1.7"><BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES"><BuildActionEntries><BuildActionEntry buildForTesting="YES" buildForRunning="YES" buildForProfiling="YES" buildForArchiving="YES" buildForAnalyzing="YES"><BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{t}" BuildableName="{name}.app" BlueprintName="{name}" ReferencedContainer="container:FORGE.xcodeproj"/></BuildActionEntry></BuildActionEntries></BuildAction><TestAction buildConfiguration="Debug"/><LaunchAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.DebuggerFoundation.Launcher.LLDB" launchStyle="0" useCustomWorkingDirectory="NO" ignoresPersistentStateOnLaunch="NO" debugDocumentVersioning="YES" debugServiceExtension="internal" allowLocationSimulation="YES"><BuildableProductRunnable runnableDebuggingMode="0"><BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{t}" BuildableName="{name}.app" BlueprintName="{name}" ReferencedContainer="container:FORGE.xcodeproj"/></BuildableProductRunnable></LaunchAction><ProfileAction buildConfiguration="Release"/><AnalyzeAction buildConfiguration="Debug"/><ArchiveAction buildConfiguration="Release" revealArchiveInOrganizer="YES"/></Scheme>\n''')
pg=obj('group:products','PBXGroup',children=arr(products),name=q('Products'),sourceTree=q('<group>'))
main=obj('group:main','PBXGroup',children=arr([sg,rg,fg,info,ent,pg]),sourceTree=q('<group>'))
project=obj('project','PBXProject',attributes='{ LastSwiftUpdateCheck = 1600; LastUpgradeCheck = 1600; }',buildConfigurationList=configs('project',{'CLANG_ENABLE_MODULES':'YES','SWIFT_VERSION':'5.0'}),compatibilityVersion=q('Xcode 14.0'),developmentRegion='de',hasScannedForEncodings='0',knownRegions=arr(['de','en','Base']),mainGroup=main,productRefGroup=pg,projectDirPath=q(''),projectRoot=q(''),targets=arr(targets))
(p/'project.pbxproj').write_text('// !$*UTF8*$!\n{ archiveVersion = 1; classes = {}; objectVersion = 56; objects = {\n'+'\n'.join(f'{i} = {v};' for i,v in objs.items())+'\n}; rootObject = '+project+'; }\n')
