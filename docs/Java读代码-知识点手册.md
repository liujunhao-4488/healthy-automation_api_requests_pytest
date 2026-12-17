# Java 读代码 · 知识点手册

> 建立于 2026-11-05 · 目标：读懂 Spring Boot 项目代码（不是会写后端）
>
> **用法**
> ① 每讲一个点，追加一条，编号递增
> ② 复习时**只看「人话解答」+「关键代码」**，两栏扫完就算过
> ③ 每节末尾的自测题，先自己答，再对答案
> ④ 每条都标了「它出现在哪」，可以直接打开对应文件对照

---

## 起点诊断（2026-11-05）

用 `AuthController.java` 的真实代码问了三个问题，三题都答不上来。结论：**不是缺三个知识点，是缺同一个底层概念**（对象是谁创建的），补完 01 后第 1、3 题会一起通。

| 问题 | 实际在考什么 | 状态 |
|---|---|---|
| `userService` 谁给它赋的值？ | IoC 容器 / 依赖注入 | → 见 **01** |
| 前端 JSON 怎么变成 `UserRegisterDTO` 的？ | Spring MVC 参数绑定 | 待补（02） |
| `UserService` 是接口，怎么找到实现类的？ | 按类型查找 Bean | → 见 **01 延伸** |

---

## 索引

| # | 知识点 | 一句话 |
|---|---|---|
| 00 | 整体三层架构 | Controller 接客、Service 干活、Mapper 取数，只能自上而下调 |
| 00B | 教材切换：student-core-system 全景 | 14 文件 / 916 行，三层齐全但机制少一半，可全读完 |
| 01 | `@Autowired` 的变量谁赋的值 | 容器启动时创建好对象，按类型塞进变量 |
| 02 | Mapper 为什么几乎是空的 | `extends BaseMapper<X>` 自带十几个 CRUD，通用的不用写 |
| 03 | URL 怎么对到方法的 | 类前缀 + 方法路径拼起来，注解只负责声明这两段 |
| 04 | JSON 变 DTO、校验失败、统一响应体 | 反序列化 → `@Valid` 只读不抛 → Advice 接住异常 → 拼 `{code,message,data}` |
| 05 | 请求进来先过谁：JWT 鉴权链 | 过滤器链 → Filter 只「贴身份」 → Security 判权限 → Controller 拿 `Principal` |
| 06 | 401 / 403 陷阱 + `@Transactional` 的测法 | 认证在 Filter 前发生、权限在 Filter 后判；事务只认 RuntimeException 才回滚 |

---

## 00 · 整体框架：三层架构与调用方向

**人话解答**

Java 后端标准叫法是**三层架构**（也叫表现层 / 业务层 / 持久层）：

| 层 | 目录 | 数量 | 管什么 | 不该管什么 |
|---|---|---|---|---|
| Controller | `controller/` | 11 | 接请求、校验参数、拼响应 | 不写业务判断、不碰 SQL |
| Service | `service/` + `service/impl/` | 9 + 8 | 业务逻辑、事务边界 | 不关心 HTTP、不关心 JSON |
| Mapper | `mapper/` | 19 | 取数 / 存数 | 不写业务判断 |

MySQL 不算一层（它是数据库，不是代码）。

**餐厅类比**：Controller = 服务员（接单上菜），Service = 厨师（做菜），Mapper = 仓库（取食材）。服务员不做菜，厨师不迎客，仓库不管客人点了什么。

**层与层只靠两个机制连接**

| 机制 | 代码长相 | 作用 |
|---|---|---|
| **注入** | `@Autowired private UserService userService;` | 拿到下一层对象（见 01） |
| **实现** | `public class UserServiceImpl implements UserService` | 接口只有签名，这个类填实现 |

⭐ 关键：Controller 里声明的类型是**接口** `UserService`，运行时塞进来的是 **`UserServiceImpl` 的对象**。所以调 `userService.login()` 实际执行的是 Impl 里的代码。这就是每个业务都有两个文件的原因——**换实现不用改调用方**（测试时换 Mock，Controller 一行不动）。

**一次请求的完整路径（登录，可照着读）**

```
POST /api/auth/login
  ↓ security/JwtAuthorizationFilter.java      门禁，每个请求先过
  ↓ controller/AuthController.java:62          @PostMapping("/login")
  ↓   @RequestBody  JSON → UserLoginDTO
  ↓   @Valid        触发 DTO 字段校验
  ↓ service/UserServiceImpl.java               userService.login(dto) ← 真正干活
  ↓ mapper/UserMapper.java                     selectByEmail(...)
  ↓   @Select 里的 SQL 执行
  ↓ entity/User.java                           一行表记录 → 一个对象
  ↓ ResponseEntity<Map> → JSON
  ↓ 中途异常 → config/GlobalExceptionHandler 统一兜底
```

**Entity 和 DTO 为什么不能合并**

| | `entity/`（19 个） | `dto/`（5 个） |
|---|---|---|
| 对应 | 一张数据库表 | 一次请求的参数 |
| 字段 | 表结构（含 id、创建时间、密码密文） | 前端实际发来的字段 |
| 谁用 | Mapper | Controller |

前端不能直接往「表」里写：注册时传的是明文密码、表里存的是密文；表里有 `create_time` 但前端不该传。DTO 是隔离带。
**点菜单（DTO）上只有“宫保鸡丁”，不会有食材编号、库存、进价——那是台账（Entity）的事。**

**改需求动哪几个文件（导航表）**

| 要做什么 | 动几处 | 具体 |
|---|---|---|
| 加一个新接口 | 4 | Controller + Service 接口 + Impl + Mapper |
| 改业务规则（如密码策略） | 1 | 只改 Impl |
| 改 SQL / 加查询条件 | 1 | 只改 Mapper |
| 表加字段 | 3–4 | Entity + DTO + Mapper + 前端 |
| 改返回格式 | 1 | Controller |

**读代码的顺序：顺着调用方向，不顺着目录**

1. `controller/AuthController.java`（82 行，看有哪些入口）
2. `service/UserService.java`（只有方法名，是能力清单）
3. `service/impl/UserServiceImpl.java`
4. `mapper/UserMapper.java`

反过来读（先看 Mapper）会不知道 SQL 是给谁用的。

---

## 00B · 教材切换：`student-core-system` 全景图

**换教材的原因（2026-11-05 决定）**

| | healthy（原教材） | student-core-system（现教材） |
|---|---|---|
| 位置 | `D:/jiankang/healthy/backend` | `C:/Users/user/Desktop/Java EE/实验/student-core-system` |
| 规模 | 76 文件 / 12264 行 | **14 文件 / 916 行** |
| 能不能全读完 | 不能，只能挑着读 | **能，两小时够** |
| 数据库 | MySQL + MyBatis-Plus | 无，数据在内存 `ArrayList` 里 |
| Service 结构 | 接口 + Impl 两个文件 | 只有一个类，没有接口 |
| 依赖注入 | `@Autowired` 字段注入（70 处） | **构造器注入，一个 `@Autowired` 都没有** |
| 技术栈 | Spring Boot 2 + MyBatis + JWT | Spring Boot 3.2 + Java 21 + Bean Validation |
| 定位 | 简历项目 | 课程实验，**读代码的练习场** |

⭐ 关键判断：**这个项目是「小而全」的标本**——三层、异常、校验、统一响应全都在，但每样只有一份，没有 19 个 Mapper 那种噪音。先把它读穿，再回 healthy 看规模，阻力小得多。

**14 个文件，按 5 组记（不用背文件名，只要知道每组干什么）**

| 组 | 包 | 文件（行数） | 一句话 |
|---|---|---|---|
| 启动 | 根包 | `ScoreQueryApplication`（15） | 唯一的 `main`，`@SpringBootApplication` 扫全包 |
| 接客 | `controller/` | `StudentController`（54）、`ScoreController`（63） | 6 个接口：3 个查、3 个写 |
| 干活 | `service/` | `ScoreService`（127） | 全部业务规则，6 个方法 |
| 取数 | `repository/` | `StudentRepository`（125） | 内存三份数据：学生 / 课程 / 成绩 |
| 数据形状 | `entity/` `dto/` | `Student`、`Course`、`Score`、2 个 DTO | entity 是"库里长什么样"，dto 是"请求带什么" |
| 包装与兜底 | `common/` `exception/` | `ApiResponse`（77）、`ErrorCode`（47）、`BusinessException`（41）、`GlobalExceptionHandler`（124） | 统一返回体、错误码表、业务异常、异常兜底 |

**依赖方向（只有这一个方向，绝不反向）**

```
Controller ──持有──> Service ──持有──> Repository ──持有──> 三个 List / Map
```

Controller 不认识 Repository，Repository 也不认识 Service。想验证：`StudentRepository.java` 的 import 里没有 `service` 也没有 `controller`。

**这个项目比 healthy 少了什么（很重要，别拿旧结论硬套）**

| healthy 里有 | 这里有没有 | 影响 |
|---|---|---|
| MySQL / MyBatis-Plus | ❌ 没有 | 02 讲的 `BaseMapper`、`QueryWrapper` **在这里完全不出现**，别去找 |
| Service 接口 + Impl | ❌ 没有 | 00 里"接口只有签名、运行时是实现类"这条，**这里看不到**——注入的直接就是类本身 |
| `@Autowired` | ❌ 一处都没有 | 01 的结论仍然成立，但**触发方式换了**：靠构造器 |
| JWT / 登录 | ❌ 没有 | 那条登录链路的读法留着，将来读别的项目再用 |
| DTO + Bean Validation | ✅ 有 | `@NotBlank` / `@Min` / `@Max` |
| 全局异常处理 | ✅ 有，而且比 healthy 更清晰 | 自定义 `BusinessException` 带错误码 |

**读代码的顺序（6 步，按这个走不会晕）**

1. `pom.xml` — 看依赖，先知道"这个项目有什么能力"（没有 jdbc / jpa 就知道不连库）
2. `ScoreQueryApplication` — 15 行，看包名和启动方式
3. `controller/StudentController` — 看有哪些入口、路径长什么样
4. `service/ScoreService` — 主线，6 个方法就是 6 条业务
5. `repository/StudentRepository` — 数据从哪来（这里会看到 `initStudents()` 硬编码 5 个学生）
6. `exception/` + `common/` — 最后看包装和兜底，因为它们是被调用方

**对照原来的手册：哪些还成立**

| 原知识点 | 在本项目里 |
|---|---|
| 00 三层架构 + 调用方向 | ✅ 完整成立，且更清楚（没有 Impl 干扰） |
| 01 「谁 new 的对象」 | ✅ 成立，但入口从 `@Autowired` 换成**构造器** |
| 02 Mapper 为什么空的 | ⚠️ 用不上（本项目没有 ORM），保留作 healthy 项目的知识 |

**自测题**

`ScoreService` 里写的是：

```java
private final StudentRepository studentRepository;

public ScoreService(StudentRepository studentRepository) {
    this.studentRepository = studentRepository;
}
```

全文没有 `@Autowired`，为什么 `studentRepository` 不是 null？

- A. 因为 `final` 会强制 Spring 赋值
- B. Spring 发现这个类只有一个构造器，就自动调用它，并且把容器里的 `StudentRepository` 对象当参数传进去
- C. `@Service` 注解会自己 `new` 一个 Repository 塞进去

**答案见文末「答案区」**

---

## 01 · `@Autowired` 的变量，谁给它赋的值

**原话疑问**（2026-11-05）

> `@Autowired private UserService userService;` 这个变量谁给它赋的值？代码里找不到 `new UserService()`。

**人话解答**

先看你已经会的写法：

```java
UserService userService = new UserServiceImpl();   // ① 造对象
userService.register(dto);                        // ② 用对象
```

「先 new 再造，再造完才用」——这条规则你已经有了。

项目里却是这样：

```java
@Autowired
private UserService userService;   // 只声明，没有 new
```

按规则推：没 new → 没赋值 → 值为 `null` → 调用方法应该抛空指针。**但服务明明跑得好好的。**

原因：**Spring 在启动的那几秒里，替你 new 了。**

启动时它做三件事：

1. **扫描**：找出所有带 `@Service` / `@Controller` / `@Repository` / `@Component` 的类
2. **创建**：给每个类 `new` 一个对象，放进一个池子里
3. **注入**：遇到 `@Autowired`，从池子里取出**类型匹配**的那个对象，赋给变量

所以 `@Autowired` 真正说的是：**「这个变量我不负责创建，你从池子里拿一个给我。」**

三个必须记住的词：

| 词 | 指什么 | 类比 |
|---|---|---|
| **IoC 容器** | 那个装对象的池子 | 公司的 IT 仓库 |
| **Bean** | 被放进池子里的对象 | 仓库里的一台电脑 |
| **依赖注入（DI）** | 「从池子取出来塞进变量」这个动作 | 入职时电脑已配到你桌上 |

用入职类比一遍：**你不会自己买电脑（不 new），IT 在你到岗前就配好了（启动时创建），你坐下就能用（注入完成）。如果漏了你这台，你就只能干坐着——那就是空指针。**

**它出现在哪**

`controller/AuthController.java:25-26`，以及全项目 **70 处** `@Autowired`。

**延伸：为什么接口能直接调用？**

`UserService` 是接口（`service/UserService.java`），里面只有方法签名没有实现。但 `userService.login(...)` 能跑，是因为：

容器里存的是 **`UserServiceImpl` 的实例**（它 `implements UserService`），Spring 按**类型**匹配时，把实现类的对象注给了接口类型的变量。

这就是为什么项目里每个 Service 都有「接口 + Impl」两个文件：**换实现不用改调用方**。测试时你把 Impl 换成 Mock，Controller 一行都不用动——这正是你在 Python 里做 mock 的那件事，Java 是在语言层面用接口做的。

**自测题**

把 `@Autowired` 删掉，保留 `private UserService userService;`，仍然调用 `userService.register(dto)`，会发生什么？

- A. 编译报错，因为没 new
- B. 能编译通过，运行时抛空指针
- C. 正常运行，Spring 会自动补上

**答案：B**

- **A 不对**：Java 里**成员变量**不初始化是合法的，默认值就是 `null`，编译不报错。只有**方法里的局部变量**才强制要求初始化。这是个容易混的点。
- **C 不对**：Spring 只认 `@Autowired` / `@Resource` 这类注解。没有注解，它根本不知道你需要注入，那个变量就一直有空。

---

## 02 · Mapper 为什么几乎空的

**原话疑问**（2026-11-05）

> `UserMapper.java` 不是几乎空的吗？

**人话解答**

对，而且不止它一个。19 个 Mapper 的实际分布：

| 行数 | 数量 | 内容 |
|---|---|---|
| 7–9 行 | **11 个** | 完全空，只有一句 `extends BaseMapper<X>` |
| 13–16 行 | 4 个 | 加了一两个方法 |
| 27–61 行 | 4 个 | 有自定义 `@Select` |

`UserMapper` 全文 8 行，一行 SQL 都没有：

```java
public interface UserMapper extends BaseMapper<User> {

}
```

**空还能用，是因为 `BaseMapper` 自带十几个通用方法**：`insert` / `deleteById` / `updateById` / `selectById` / `selectList` / `selectCount` / `selectPage` …

⭐ **`<User>` 这个泛型不只是类型标记**，框架靠它知道表名：

```
BaseMapper<User>  ──泛型──>  User 类
                                ↓ @TableName("user")   → 表名
                                ↓ @TableField          → 列名
                                ↓
                        自动生成 SELECT / INSERT / UPDATE / DELETE
```

所以 `entity/` 上那些 `@TableName` / `@TableId` / `@TableField` **不是给人看的，是给框架拼 SQL 用的**。

**那条件查询写在哪？用 `QueryWrapper`**

`UserServiceImpl.java:119` 的真实代码：

```java
public User findByEmail(String email) {
    return userMapper.selectOne(new QueryWrapper<User>().eq("email", email));
}
```

`new QueryWrapper<User>().eq("email", email)` 就等于 SQL 里的 `WHERE email = ?`：

| Java 写法 | 等价 SQL |
|---|---|
| `selectOne(wrapper)` | `SELECT * FROM user WHERE ... LIMIT 1` |
| `eq("email", x)` | `WHERE email = x` |
| `orderByDesc("create_time")` | `ORDER BY create_time DESC` |
| `selectList(wrapper)` | 返回 List |

**所以层次是这样递进的：**

1. `BaseMapper` 给**方法**（增删改查的骨架）
2. `QueryWrapper` 给**条件**（WHERE 部分）
3. `@Select` 只在上面两样都表达不了时才写（多表联查、复杂聚合）

`UserMapper` 空着，说明用户表的操作全落在第 1、2 层就解决了，根本不需要写 SQL。

**读代码的实用规则**

| Mapper 行数 | 怎么办 |
|---|---|
| ≤ 13 行 | **直接跳过**，标准 CRUD，看类名就知道能干什么 |
| ≥ 27 行 | 值得看，有自定义逻辑 |

19 个里只有 4 个需要打开。

**自测题**

`userMapper.selectOne(new QueryWrapper<User>().eq("email", email))` 等价于哪条 SQL？

- A. `SELECT * FROM user`
- B. `SELECT * FROM user WHERE email = ?`
- C. `UPDATE user SET email = ?`

**答案：B**

`selectOne` 表示“只取一条”（等价于加了 `LIMIT 1`），`eq("email", email)` 是 WHERE 条件。A 少了条件会查出全表，C 是更新语句——`selectOne` 不写库。

---

## 03 · URL 是怎么对到某个方法上的

**原话疑问**（2026-11-09）

> 接口路径和一个方法，Spring 靠什么把它们对起来？

**人话解答**

一次请求身上只有一条信息：`GET /api/students/2021001/scores`。**方法名 Spring 根本不看**（方法叫 `listScores` 还是 `abc` 都无所谓），它只比对注解里写的路径。

四个注解，从外到内分四层，各管一段：

| 注解 | 打在哪 | 管什么 | 本例 |
|---|---|---|---|
| `@RestController` | 类 | 这个类对外接请求；返回对象自动转 JSON | — |
| `@RequestMapping` | 类 | **类级**路径前缀，全类共用 | `/api` |
| `@GetMapping` | 方法 | **方法级**路径，同时限死请求方法 = GET | `/students/{studentNo}/scores` |
| `@PathVariable` | 参数 | 把 `{}` 那段的实际值挖出来，塞进同名参数 | `2021001` → `studentNo` |

⭐ 核心规则只有一条：**真实路径 = 类前缀 + 方法路径**，是加法。

```
GET /api/students/2021001/scores
      └┬─┘ └──────────┬─────────────┘
    类前缀          方法路径
       └─────── 拼起来唯一匹配 ───────┘
                    ↓
    StudentController.listScores(studentNo = "2021001")
```

`/students/{studentNo}/scores` 里的 `{}` 是**占位符**，代表"这一段是变化的"。`@PathVariable String studentNo` 靠**名字相同**把它取出来——所以括号里的名字和参数名必须一字不差，改了名字就对不上（Spring 启动时直接报错说缺参数）。

**延伸：为什么是 `@RestController` 而不是 `@Controller`**

| | `@Controller` | `@RestController` |
|---|---|---|
| 方法返回值默认当什么 | 一个**页面名**，去找模板文件（Thymeleaf / JSP） | 一个**对象**，直接转 JSON |
| 想返回 JSON 要额外写 | 每个方法加 `@ResponseBody` | 不用 |

`@RestController` = `@Controller` + `@ResponseBody`（一次管全类）。本项目一个模板文件都没有，所以全用它。
**实用价值**：看到 `@RestController` 就知道这个接口吐 JSON，不是吐页面。

**它出现在哪**

- `controller/StudentController.java:21-53` —— 3 个 GET，最干净的一份
- `controller/ScoreController.java:26-62` —— 同一套规则，注解换成 `@PostMapping` / `@PutMapping` / `@DeleteMapping`

**读代码的实用技巧**

想知道一个接口的真实路径，**必须回到类上找 `@RequestMapping`**。它离方法可能三十行，读方法时视线只落在方法那一行，极易漏看 → 于是把 `/api` 又写一遍，拼成 `/api/api/...`，接口 404。

同理，`@GetMapping` / `@PostMapping` / `@PutMapping` / `@DeleteMapping` 四个只是"顺带限定了请求方法"，路径规则完全一样。

**自测题**

给 `StudentController` 加一个新接口 `GET /api/courses/{courseId}`，查单门课程。哪个写法对？

- A. 方法上 `@GetMapping("/courses/{courseId}")`，参数上 `@PathVariable String courseId`
- B. 方法上 `@GetMapping("/api/courses/{courseId}")`，参数上 `@PathVariable String courseId`

**答案：A**

| 选项 | 方法路径 | 类前缀 | 拼出来 |
|---|---|---|---|
| A | `/courses/{courseId}` | `/api` | `/api/courses/2021001` ✅ |
| B | `/api/courses/{courseId}` | `/api` | `/api/api/courses/2021001` ❌ 404 |

B 的错误不在语法，在**没注意到类上已经写过前缀了**。

---

## 04 · JSON 怎么变成对象、校验失败谁抛、统一响应体谁拼

**原话疑问**（2026-11-09，起点诊断三题里的第 2 题）

> 前端发来一串 JSON，`@RequestBody` 之后怎么就变成一个 `ScoreCreateRequestDTO` 了？校验不过返回 400 是谁做的？返回的 `{code,message,data}` 又是谁套上去的？

**人话解答**

这一条其实是**四个动作串起来**的，缺哪一环都会出「测的时候看着对、其实没覆盖」的 bug。

先看教材里最干净的一个写接口（`ScoreController.java:40-44`）：

```java
@PostMapping("/scores")
public ResponseEntity<ApiResponse<Score>> create(@Valid @RequestBody ScoreCreateRequestDTO request) {
    Score created = scoreService.create(request);                       // ① 业务
    return ResponseEntity.status(HttpStatus.CREATED).body(ApiResponse.ok(created));  // ② 包装
}
```

拆成四个动作：

| # | 动作 | 谁做的 | 发生在哪 |
|---|---|---|---|
| 1 | `"{"score":95}"` 这串文本 → `ScoreCreateRequestDTO` 对象 | Spring MVC 的**消息转换器**（`MappingJackson2HttpMessageConverter`） | 进入方法**之前** |
| 2 | 字段检查（非空、0–100、长度） | Bean Validation，被 `@Valid` **触发** | 进入方法**之前** |
| 3 | 校验失败 → 抛 `MethodArgumentNotValidException` → 被 `@RestControllerAdvice` 接住 → 转成 400 | `GlobalExceptionHandler.java:37-45` | 第 3 步：方法**根本没执行** |
| 4 | 成功 → 方法返回的对象 → 转成 JSON → 外面套 `{code,message,data}` | `ApiResponse` + `ResponseEntity` | 方法**返回之后** |

⭐ 关键一：**`@Valid` 自己不检查，它只是开关。** 真正的检查器是 Hibernate Validator，它才去看字段上的 `@NotBlank` / `@Min`。所以：
- 忘写 `@Valid` → 校验整段**静默不生效**，脏数据直接进 Service；
- 写了 `@Valid` 但 DTO 字段没注解 → 也是静默通过。

💡 测开的视角：**这两件事都能写出「测了但没测住」的假通过用例**——你用「故意传错值，期望 400」的用例去测，如果后端没写校验注解，用例会红，好；但如果你的用例断言只是「状态码不是 200」，那 500 也会被你判成通过。所以断言要写**具体状态码 + 错误码**，这两点恰好是 `assert_ok` / `assert_error` 干的事。

⭐ 关键二：**谁把异常变观了 400，是 `@RestControllerAdvice`。** `GlobalExceptionHandler.java` 上的这个注解有两个意思：

| 写法 | 意思 |
|---|---|
| `@RestControllerAdvice` | 拦**所有** Controller 抛出的异常（不写 `basePackages` 就是全包） |
| `@ExceptionHandler(XxxException.class)` | 只接这个类型；**在继承关系里，Spring 挑离异常类型最近的那一个** |

所以教材项目里 `BusinessException` 和 `Exception` 同时存在时，一定是 `BusinessException` 先被接住，不会掉进兜底变 500（`GlobalExceptionHandler.java:115-123` 的类注释就是在说这件事）。

**⭐ 关键的第三点：正常情况下 Controller 里 `try/catch` 是「反模式」**

教材这么做：

```java
// ScoreController —— 不 catch，交给 Advice
public ResponseEntity<ApiResponse<Score>> create(...) { return ...; }

// Service —— 规则不满足就 throw
if (studentRepository.findByStudentNo(studentNo) == null) {
    throw new BusinessException(ErrorCode.STUDENT_NOT_FOUND, HttpStatus.NOT_FOUND, "学生不存在");
}
```

healthy 的两个接口是这么写的：

```java
// backend/.../controller/AuthController.java:51-69
@PostMapping("/login")
public ResponseEntity<?> login(@Valid @RequestBody UserLoginDTO loginDTO) {
    try {
        ...
        return ResponseEntity.ok(response);
    } catch (Exception e) {                 // ← 把什么都接住了
        Map<String, Object> response = new HashMap<>();
        response.put("code", 400);
        response.put("message", e.getMessage());
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(response);
    }
}
```

同一套方法，两种代价：

| | 教材（throw + Advice） | healthy（Controller 里 catch） |
|---|---|---|
| 状态码 | 404 / 409 / 415 / 500 各回各的 | **一律 400** |
| 返回体 | 统一 `{code,message,data}` | `data` 键都没有（`null`） |
| 测的时候看什么 | 状态码有区分度，**用例能精确定位是哪类错** | 400 承载了所有错误，**用例区分不出是参数错、重复提交、还是挂了** |
| 排查 | 日志里能看到异常类型 | `e.getMessage()` 可能直接把 SQL 异常拼给用户 |

**这就是测开该报的 bug**：面试验证一条「重复录入返回 400 而不是 409」，如果开发说「400 也是错啊」，你就能回：**400 和 404 在自动化里是两种断言分支，状态码被压平 = 测试判断力被压平**。

**它出现在哪**

- `student-core-system/.../controller/ScoreController.java:40-62` —— 正例：throw + `ResponseEntity` 状态码 201 / 200 / 204
- `student-core-system/.../exception/GlobalExceptionHandler.java` —— 8 个 handler 的分工表
- `healthy/backend/.../controller/AuthController.java:28-69` —— 反例
- `healthy/backend/.../config/GlobalExceptionHandler.java` —— 只有 1 个 handler，**其余异常全部落到 Spring 默认错误页**（`timestamp/status/error/path` 的格式），这跟 `code/message/data` 不一致，前端 `http.js` 兜底会直接展示英文 `Internal Server Error`

**延伸：`ApiResponse<T>` 里的 `<T>` 是什么**

`ApiResponse<T>` = 「统一响应体，data 那个位置放的是什么类型由我来定」。`ApiResponse<Score>` 的 data 是一个 `Score`，`ApiResponse<List<Student>>` 的 data 是一个列表。和手册 02 的 `BaseMapper<User>` 是同一个东西——**泛型让「同一套壳、不同肉」不用写 N 份**。

**自测题**

`ScoreController.update` 的参数先写了 `@Valid @RequestBody ScoreUpdateRequestDTO`，但 DTO 的 `score` 字段忘了加 `@Min/@Max`。客户端传 `{"score": 999}`，会发生什么？

- A. 返回 400，因为 `@Valid` 会拒绝所有超范围的值
- B. 校验通过，一路走到 Service，**如果不另外校验就会写进库里**
- C. 编译报错，`@Valid` 要求 DTO 至少有一个注解

**答案见文末「答案区」**

---

## 05 · 请求进来先过谁：JWT 鉴权链

**原话疑问**（2026-11-09，起点诊断三题里的第 1 题）

> 我没带 token 打一个接口，为什么会返回 401？这个 401 是谁写的？带了 token 之后 Controller 怎么知道「我是谁」？

**人话解答**

一条请求进入 Spring Boot 的顺序，按「先到后到」是：

```
HTTP 请求
  ↓ Tomcat
  ↓ 一级 Filter 链（Tomcat 自带 + Spring 注册的）
  ↓ JwtAuthorizationFilter.doFilterInternal()   ← 你的过滤器
  │    ① 取 Authorization: Bearer xxx
  │    ② 验签+过期
  │    ③ 查 user → 把身份塞进 SecurityContext
  ↓ 二级 Filter 链（Spring Security 的 UsernamePasswordAuthenticationFilter 等）
  │    ④ FilterSecurityInterceptor 看规则：这个路径要不要登录 / 要不要 ADMIN
  │        不通过 → 401（没身份）或 403（有身份但角色不够）
  ↓ DispatcherServlet
  ↓ @RestController 方法
  ↓   Principal principal  ← 第 ③ 步塞进去的那个身份
```

看 `JwtAuthorizationFilter.java:32-49`，整个方法只有三件事：**取 token → 验 → 写身份**。注意它**从不自己返回 401**，因为：

> **「token 无效」在这里只意味着「不写身份」，不意味着「拒绝」。拒绝对不对、要不要临时放行那几个白名单路径，是后面的规则决定的。**

这就是为什么一个接口能同时被 `permitAll()` 和需要登录两种状态访问——**过滤器只管「你能不能带身份」，规则才管「要不要身份」**。

**三个安全组件各管什么（healthy 用，教材没有）**

| 组件 | 位置 | 一句话 |
|---|---|---|
| `JwtAuthorizationFilter extends OncePerRequestFilter` | `security/` | 带 token 就验、验过就把 `userId` 塞进 `SecurityContext`，**不拦截** |
| `SecurityFilterChain`（`security/SecurityConfig.java:97-136`） | `config/` | 给每条路径「要不要身份、要什么角色」定规则 |
| `authenticationEntryPoint` / `accessDeniedHandler` | 同上 105 / 86 行 | 规则判不过时，**401 / 403 的 JSON 是谁写的** |

`SecurityConfig.java:115-133` 的规则表（面试可能要你复述）：

| 路径 | 要求 |
|---|---|
| `OPTIONS /**` | `permitAll` —— CORS 预检不带 token |
| `/auth/**` `/api/auth/**` | `permitAll` |
| `/admin/**` `/user/admin/**` `/article/admin/**` … | `hasRole("ADMIN")` |
| 其他 | `authenticated()`（有身份就行） |
| 会话策略 | `STATELESS` —— 服务端不存 session，全靠 token |

⚠️ **路径前缀有两套**（`/admin/**` 和 `/api/admin/**`），原因是 `@RequestMapping` 写的是 `/admin` 而不是 `/api/admin`，而 server 的 `context-path` 是 `/api`。真实路径 = context-path + 类前缀 + 方法路径，和手册 03 是同一套加法，只是多了一层前缀。事件：加一个 admin 接口忘了同时写两套，接口就会变成「登录了但没拦」。——**这是测开该写的用例（未登录打 admin 接口，期望 401 而不是 200）。**

**Controller 怎么拿到「我是谁」**

```java
// healthy/.../controller/HealthInfoController.java:60-61
@GetMapping("/info")
public ResponseEntity<?> getHealthInfo(Principal principal) {
    // principal.getName() 就是 Filter 里塞进 SecurityContext 的 userId
}
```

`Principal` 是 Spring Security 注入的一个「当前登录人」代理。⚠️ 两个必踩的点：

1. **有安全配置时，未登录根本到不了 Controller。** `SecurityConfig` 的 `authenticationEntryPoint` 在第 ④ 步就把请求拦下返回 401，Controller 里看到的 `Principal` **永远不是 null**——这是「能跑」的前提。
2. **一旦有人把某条路径改成 `permitAll()`，这段前提就消失了。** 这时未登录请求会真的进入 Controller，`principal.getName()` → **NPE → 500**：错误码从「没登录」变成「服务器挂了」。测开的用例表里 **401 和 500 是两个断言分支**，只有分开断言，才能从「500」反推出「某人把权限放开了」。
3. 顺带纠一个常见误解：**401 和 403 几乎不会落在同一个 Handler 里**。规则判「没身份」→ `authenticationEntryPoint`（401）；判「有身份但角色不够」→ `accessDeniedHandler`（403）。两者各自手写 JSON，格式容易不一致。

**它出现在哪**

- `healthy/backend/src/main/java/com/health/security/JwtAuthorizationFilter.java`（59 行）
- `healthy/backend/src/main/java/com/health/config/SecurityConfig.java:97-136`
- `healthy/backend/src/main/java/com/health/controller/HealthInfoController.java:37-126`（5 个方法全带 `Principal`）

**自测题**

`JwtAuthorizationFilter` 里只在 token 合法时**写身份**，从不返回 401。那么「未登录访问受保护接口返回 401」是谁做的？

- A. `JwtAuthorizationFilter` 发现 token 无效就返回 401
- B. 过滤器链后面的规则判断发现 `SecurityContext` 里没有身份，走 `authenticationEntryPoint` 返回 401
- C. Controller 里自己写 `if (principal == null) return 401`

**答案见文末「答案区」**

---

## 06 · 401/403 陷阱 + `@Transactional` 的测法

**原话疑问**（2026-11-09）

> `@Transactional` 加在哪儿才对？测开怎么测它？为什么「加了事务就安全了」不成立？

### 一、`@Transactional` 放在哪

healthy 的代码只加在 **ServiceImpl 的方法上**（`DietRecordServiceImpl.java` 5 处），类上没有。这条规矩来自 Spring 事务的底层实现：

> Spring 给这个方法**套了一层代理**，进入前 `BEGIN`，正常返回 `COMMIT`，抛异常 `ROLLBACK`。
> 而被代理的是**从 Controller 调进来的那个调用**——Controller 只持有 `DietRecordService` 接口，容器注入的其实是这个接口的代理对象。所以事务必须加在 **Controller → Impl 的边界上**。

三件事跟着就定了：

| 做法 | 结果 | 原因 |
|---|---|---|
| 加在 Controller | ❌ | 事务包住了整个 Controller 方法，粒度粗，而且 Service 里再调 Service 时边界乱 |
| 加在 Mapper | ❌ | 一条 SQL 本身就是原子的，加了没意义 |
| 加在 Impl 的 public 方法 | ✅ | 调用方拿到的是代理 |
| **同一个类里 A 调 B（B 带注解）** | ❌ 事务不生效 | 自调用不走代理 |
| 加在 `private` / `final` 方法 | ❌ | 代理接不住 |

**回滚只认 RuntimeException**：`ScoreService.create` 抛的 `BusinessException extends RuntimeException` → 回滚；如果抛的是 `checked` 异常（比如 `IOException`），**默认不回滚**，得写 `@Transactional(rollbackFor = Exception.class)`。

### 二、测开怎么测事务

同一个方法里写了**两张表**（`DietRecordServiceImpl.create` 是主表 + 明细表），事务就是「要么都进、要么都不进」。

**测法（三条，按成本从低到高）**

| 测法 | 怎么做 | 能抓到什么 |
|---|---|---|
| 1. 代码审读 | 看写入是否跨两张表 / 跨两次 SQL；看该方法有没有 `@Transactional`；看抛的异常是不是 RuntimeException | 「该加没加」 |
| 2. 异常注入 | 构造一个让**第二步**失败的数据（如明细里给的食材 id 不存在），打这个接口，然后**直接查库**断言主表也没多这一行 | 「加了但没生效」（自调用、异常类型不对） |
| 3. 断言「落库对账」 | 每条写接口后不做 200 断言就完事，还要 `SELECT` 一次对账 | 「接口返回 200 但其实没写进去」 |

⭐ 测开的独门视角：**事务是黑盒最看不见的东西**——接口返回 200 不等于数据一致。所以你的用例要**接口 + 库**双断言，这正是你手上「直连测试库对账」比纯接口断言硬的地方。这一条可以直接背下来。

### 三、一个真实的「事务 + 401」叠加陷阱

再回到 05 的延伸场景：**没登录打 admin 接口**。

- 期望：401（Auth Entry Point）
- 真实可能：如果 Controller 先用了 `Principal` → **NPE（500）**；如果 NPE 发生在带 `@Transactional` 的 Service 里，还会多一次回滚日志。
- 因此这条用例**必须断言「具体状态码 = 401」**，而不是「状态码 >= 400」。这也是 `assert_error` 要传期望码的原因。

**它出现在哪**

- `healthy/backend/.../service/impl/DietRecordServiceImpl.java:46 / 64 / 95 / 116 / 128`
- `healthy/backend/.../service/impl/AssistantChatServiceImpl.java:190-196`（注释明说「故意没有 `@Transactional`」——SSE 流式推送场景，长事务会一直占着连接，这是反例样本）
- `healthy/backend/.../service/impl/HealthArticleServiceImpl.java:198 / 227 / 243 / 273`

**自测题**

`ScoreService.create` 里先 `studentRepository.save(created)` 保存成绩，接着一个「给成绩算等级」的步骤抛了 `IOException`（checked）。这次成绩会被回滚吗？

- A. 会回滚，抛异常就回滚
- B. 不会回滚，因为默认只回滚 RuntimeException，要写 `rollbackFor = Exception.class`
- C. 不会回滚，因为教材项目没有数据库

**答案见文末「答案区」**

---

## 答案区

> 约定：**文末第一段必须是「00B 自测题」**，新答案插在 00B 这一段**前面**（即紧贴本约定下面）。2026-11-09 有一次编辑按这个习惯插，导致 00B 的答案被顶到 04 后面，已修正。

**00B 自测题 → 答案：B**

- **A 不对**：`final` 只是"赋过一次就不能再改"，它管的是**改**，不管**第一次谁赋**。`final` 字段如果谁都没赋值，编译期就报错——所以它能保证"一定有值"，但保不了"值从哪来"。
- **C 不对**：`@Service` 只是给这个类贴个标签，告诉 Spring"启动时把我 new 出来放进池子"。它不会去 new 别的类。
- **B 对**：Spring 定了个规矩——**一个类如果只有一个构造器，就不需要写 `@Autowired`，直接用它**。构造器的参数类型是 `StudentRepository`，Spring 就从池子里找一个这个类型的对象传进去。这叫**构造器注入**。

和 `@Autowired` 字段注入的区别，一句话：**字段注入是"对象先造好，再往字段里塞"；构造器注入是"造的时候就得把材料递进去"**。类比：前者是装修完再搬家具，后者是盖房子时钢筋水泥必须到位。

⭐ 这也是为什么字段都写成 `private final`：**值只能在构造器里定一次，之后谁也改不了**，对象一造出来就是完整可用的状态。

**04 自测题 → 答案：B**

- **A 不对**：`@Valid` 只是开关，`score` 字段上什么注解都没写，检查器就**没有规则可执行**，999 一路放行。
- **C 不对**：`@Valid` 对 DTO 里有没有注解**没有任何要求**，编译期也不检查。
- **B 对**：校验链是「`@Valid` 触发 → 字段注解提供规则」。缺一截，链就断在那一刻且**不报错**。所以测开的用例必须**覆盖边界值本身**（0 / 100 / -1 / 101），不能只假设「框架会校验」。这也是为什么 `HealthInfoDTO.java:21-22` 特意注释 `@Min` 和 `@DecimalMin` 的区别：`@Min` 只支持整数，`height/weight/bloodSugar` 是 `Double`，**用错了会静默不生效**。
- 💡 为什么 `@Valid` 自己不检查？它就像「开关」，真正执行规则检查的 Hibernate Validator 只认字段上的约束注解。**两样缺一，校验链静默断裂**——这是测开最常踩的「以为测了，其实没测住」。

**05 自测题 → 答案：B**

- **A 不对**：`JwtAuthorizationFilter` 只负责「验 token、写身份」，**永不直接返回 401/403**，你读它的代码（59 行）看不到任何 `response.setStatus`。
- **C 不对**：Controller 里写 `if (principal == null)` 相当于把权限判断散落各处，而且**已经放行进了业务层**——真实项目靠入口统一拦。
- **B 对**：401 是 `SecurityConfig.java:105-112` 的 `authenticationEntryPoint` 手写的 JSON。
  ⚠️ 这段 JSON 是**手写字符串**，不是 `ApiResponse` 序列化出来的，所以**它和其他接口的响应体长得不一样、容易漏 `data` 字段**——这是测开能报的一条。
  ⚠️ 同理，**403 是 `accessDeniedHandler`**（`SecurityConfig.java:84-94`）：已登录但角色不够才走这里。**401 和 403 是两段代码、两个入口**，这就是「用例要分两条」的原因。

**06 自测题 → 答案：B**

- **A 不对**：Spring 默认**只对 RuntimeException（及 Error）回滚**，checked 异常默认提交——这是这条设计历史遗留的坑。
- **C 不对**：教材项目确实没有数据库，但题目问的是事务规则本身；就算有数据库，答案也是 B。
- **B 对**：要「任何异常都回滚」就写 `@Transactional(rollbackFor = Exception.class)`。测开视角：**「有 `@Transactional` 注解」不等于「会回滚」**，后者还要看异常类型 —— 这就是为什么测法 2（异常注入）比读代码客观。

---

## 待补清单

> 教材已换成 `student-core-system`，清单按新项目重排。标「healthy」的条目留到回读原项目时再说。
>
> **状态口径**：✅ 已讲 = 本手册里有正文；待讲 = 有正文前只记在清单里，**别主动展开**；下次讲新点从 **07** 起。

| # | 知识点 | 触发场景 | 状态 |
|---|---|---|---|
| 03 | `@RestController` / `@GetMapping` / `@PathVariable` 谁把 URL 对到方法的 | 读 `StudentController` 时 | ✅ 已讲 2026-11-09 |
| 04 | `@RequestBody` + `@Valid` 怎么把 JSON 变成 DTO，校验失败谁抛、统一响应体谁拼 | 读 `ScoreController.create` 时 | ✅ 已讲 2026-11-09 |
| 05 | JWT 鉴权链：Filter 只贴身份、规则才决定 401/403、`Principal` 从哪来 | 读 healthy 的 `security/` + `SecurityConfig` 时 | ✅ 已讲 2026-11-09（兼答原「`BusinessException` 怎么被接住」中的兜底部分） |
| 06 | `@Transactional` 加在哪层、回滚只认 RuntimeException、测开怎么测事务 | 读 `DietRecordServiceImpl` 时 | ✅ 已讲 2026-11-09（兼并入原 09） |
| 06B | 401 陷阱：`Principal` 为 null → NPE → 500，用例要断言具体状态码 | 补 admin 权限用例时 | ✅ 已讲 2026-11-09（06 第三节） |
| 07 | `update()` 只 `setScore` 没 `save`，为什么数据真的改了 | 读 `ScoreService.update` 时 | 待讲 · **触发条件：动手后台项（D9–D11）遇到内存对象时才讲** |
| 08 | 内存 `List` 做存储的坑（多线程 / 重启丢数据 / 测开的视角） | 读完主线后；也是后台项 1️⃣ 权限矩阵用例的背景 | 待讲 |
| 10 | `@Select` 写在接口上怎么执行（healthy，MyBatis） | 补 78 接口里带自定义 SQL 的那个接口时 | 待讲 |
| 11 | 依赖漏洞扫描（`fastjson 2.0.32` 在 classpath 上但没用） | 面试前最后一次清理 | 待讲 |

**新增提醒（2026-11-09）**：原「04 校验失败谁抛」「05 `BusinessException` 怎么被接住」两条已并入新的 04；原「09 `@Transactional`」并入 06。后续新讲的知识点从 **07** 起编号。

