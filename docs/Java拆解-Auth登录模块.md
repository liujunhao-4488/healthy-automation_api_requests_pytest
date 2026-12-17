# Java 拆解 · Auth 登录模块

> 建立于 2026-11-09 · 教材：`backend/src/main/java/com/health/`
>
> **为什么拆这个模块**：全项目最小的一整套五件套，**总共 401 行**。对比 `HealthArticleController` 单文件 980 行、`RecipeServiceImpl` 2989 行 —— 那种拆开讲不完。
> 而且这套代码是起点诊断（2026-11-05）问三题都答不上的那套，现在拆完等于一次补齐。

| 顺序 | 文件 | 行数 | 回答什么问题 |
|---|---|---|---|
| 1 | `controller/AuthController.java` | 82 | 请求怎么进来的 |
| 2 | `dto/UserLoginDTO.java` `dto/UserRegisterDTO.java` | 17 / 25 | 请求长什么样、谁在把关 |
| 3 | `service/UserService.java` | 33 | 这个模块能干几件事 |
| 4 | `service/impl/UserServiceImpl.java`（login 方法） | 16 | 密码怎么比对的 |
| 5 | `mapper/UserMapper.java` + `entity/User.java` | 8 / 37 | 数据从哪张表来 |

---

## 1 · AuthController（82 行，主线只有 19 行）

把 `try/catch` 和拼 Map 全砍掉：

```java
@PostMapping("/login")
public ResponseEntity<?> login(@Valid @RequestBody UserLoginDTO loginDTO) {
    String token = userService.login(loginDTO);               // ① 校验账号密码 + 签发令牌
    User user = userService.findByEmail(loginDTO.getEmail()); // ② 再把用户捞出来
    return ResponseEntity.ok(buildUserPayload(user, token));  // ③ 拼成响应
}
```

| 元素 | 作用 |
|---|---|
| `@PostMapping("/login")` | 类上 `@RequestMapping("/auth")` → 真实路径 `/auth/login`，只收 POST |
| `@RequestBody` | 请求体 JSON → `UserLoginDTO` 对象（Spring 帮你 `new` 并填字段） |
| `@Valid` | 触发 DTO 上的约束注解；**不通过则在方法体执行前就返回 400** |
| `ResponseEntity<?>` | 能自己指定 HTTP 状态码（`ok()` = 200，`status(...)` = 任意码） |
| `Map<String,Object>` | 手拼响应体 `{code, message, data}` |

### 这段是"反例"，值得专门看

```java
try {
    ...
} catch (Exception e) {
    log.error("登录失败: {}", e.getMessage());
    Map<String, Object> response = new HashMap<>();
    response.put("code", 400);
    response.put("message", e.getMessage());
    return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(response);
}
```

两个毛病：

1. **重复**：`register` 里有几乎一模一样的一段，以后每加接口抄一遍。
2. **违背三层原则**：`"密码错误"` 是 Service 抛的，但"该回 400"是 Controller 定的 —— 业务语义漏进了接客层。

对比 `ScoreController`（后来写的代码）：

```java
@PostMapping("/scores")
public ResponseEntity<ApiResponse<Score>> create(@Valid @RequestBody ScoreCreateRequestDTO request) {
    return ResponseEntity.status(HttpStatus.CREATED).body(ApiResponse.ok(scoreService.create(request)));
}
```

**一个 try/catch 都没有**，因为 `BusinessException` 由 `GlobalExceptionHandler` 统一兜底。
→ 老代码 vs 新代码并存，这正是手册 05（`@RestControllerAdvice`）要解决的问题。

---

## 2 · DTO（17 + 25 行）

`UserLoginDTO.java` 全文：

```java
@Data
public class UserLoginDTO {

    @NotBlank(message = "邮箱不能为空")
    @Email(message = "邮箱格式不正确")
    private String email;

    @NotBlank(message = "密码不能为空")
    private String password;
}
```

| 注解 | 谁提供的 | 作用 |
|---|---|---|
| `@Data` | Lombok | 编译时自动生成 getter/setter/toString，否则要手写 30+ 行 |
| `@NotBlank` | Bean Validation | 不能为 null、不能为空串、不能全是空格 |
| `@Email` | Bean Validation | 简单的邮箱格式校验 |

### 校验到底是谁执行的

```
请求进来
  ↓ Spring MVC 发现参数上有 @Valid
  ↓ 调用 Validator 扫 DTO 上的约束注解
  ↓ 有违规 → 抛 MethodArgumentNotValidException
  ↓ GlobalExceptionHandler / Spring 默认处理 → 400
方法体一行都没执行
```

⭐ 所以方法体里**永远不需要写**"邮箱不能为空"这种判断 —— 那是入口的事，不是业务的事。

### 为什么不能直接收 `User` 实体

| | `User`（entity，37 行） | `UserLoginDTO`（17 行） |
|---|---|---|
| 对应 | 数据库 `user` 表 | 一次登录请求 |
| 字段 | id / username / password(密文) / email / phone / avatar / role / status / createTime … | 只有 email + password |
| 风险 | 前端能塞 `role` 把自己改成管理员、能塞 `status` 解封 | 只能传两个字段，塞别的直接忽略 |

**DTO 是隔离带**：进来的门只开两个孔。

---

## 3 · UserService 接口（33 行）

```java
public interface UserService extends UserDetailsService {

    User register(UserRegisterDTO registerDTO);
    String login(UserLoginDTO loginDTO);
    UserDetails loadUserByUserId(Long userId);
    User findByEmail(String email);
    User findById(Long id);
    User updateProfile(Long userId, UserProfileUpdateDTO profileDTO);
    List<User> listUsers();
    User updateUserStatus(Long userId, Integer status);
    String resolveRole(User user);
    boolean isAdmin(User user);
}
```

**一行实现都没有** —— 它是"能力清单"，读它就知道这个模块能干什么，不用翻 199 行实现。

| 细节 | 说明 |
|---|---|
| `extends UserDetailsService` | Spring Security 的约定接口，要求实现 `loadUserByUsername`，门禁鉴权时要用 |
| `login` 返回 `String` 而不是 `User` | 返回值是 **JWT 令牌**，不是用户对象 |
| 为什么要有接口 | 调用方只依赖"能做什么"，不依赖"怎么做" → 换实现不改 Controller；测试时换 Mock（跟你在 Python 里 mock 是同一件事） |

---

## 4 · UserServiceImpl.login（16 行）—— 重点

```java
@Override
public String login(UserLoginDTO loginDTO) {
    User user = findByEmail(loginDTO.getEmail());
    if (user == null) {
        throw new RuntimeException("用户不存在");
    }

    if (user.getStatus() != null && user.getStatus() == 0) {
        throw new RuntimeException("账号已被禁用");
    }

    if (!passwordEncoder.matches(loginDTO.getPassword(), user.getPassword())) {
        throw new RuntimeException("密码错误");
    }

    return jwtUtil.generateToken(user.getId());
}
```

四步，缺一不可：

| 步骤 | 干什么 | 失败后果 |
|---|---|---|
| 1 查人 | 按邮箱查 `user` 表 | 抛"用户不存在" |
| 2 查状态 | `status == 0` 表示被禁用 | 抛"账号已被禁用" |
| 3 比密码 | `passwordEncoder.matches(明文, 密文)` | 抛"密码错误" |
| 4 发令牌 | `jwtUtil.generateToken(userId)` | 返回 token 字符串 |

### 密码是怎么比对的（关键）

数据库里存的是 **BCrypt 密文**，注册时 `passwordEncoder.encode(明文)` 生成，例如：

```
$2a$10$N9qo8uLOickgx2ZMRZoMyeIjZAgcfl7p92ldGxad68LJZdL17lhWy
```

`matches(明文, 密文)` 的做法是：**从密文里取出那次用的盐，用同样的算法把明文再算一遍，比较结果**。不是解密 —— BCrypt 不可逆。

所以：

- `encode` 每次结果都不一样（盐随机），同一个密码存两次密文不同
- 但 `matches` 都能返回 true
- **永远不要试图"把密文还原成明文"**，没这条路

### 为什么抛 `RuntimeException` 而不是自定义异常

因为它会被 `AuthController` 的 `catch (Exception e)` 一网打尽，取 `e.getMessage()` 当提示语。这是老写法的省事做法。
新代码里应该抛 `BusinessException(ErrorCode.XXX)`，由全局处理器翻译成状态码 —— 两者的差别就是"错误码写在业务里"vs"错误码写在 Controller 里"。

### 一个可以拿去面试讲的取舍

现在区分了"用户不存在"和"密码错误"：

| 做法 | 好处 | 坏处 |
|---|---|---|
| **区分**（现状） | 用户知道是邮箱没注册还是密码打错了，体验好 | 攻击者可以逐个邮箱试，**枚举出哪些邮箱已注册** |
| **统一提示**"邮箱或密码错误" | 防枚举，安全最佳实践 | 用户不知道错在哪，体验差 |

大型系统（微信、银行）通常选统一提示。这个项目为了体验选了区分 —— **这是有意识的取舍，不是 bug**。面试问"你觉得登录接口有什么安全问题"，这就是标准答案之一。

---

## 5 · UserMapper（8 行）+ User（37 行）

```java
public interface UserMapper extends BaseMapper<User> {

}
```

8 行、零 SQL —— 回扣手册 02：`BaseMapper<User>` 靠泛型知道表名，自带 `insert` / `selectById` / `selectOne` / `updateById` 等十几个方法。

`User.java`（37 行）关键在类上的注解：

```java
@TableName("user")          // ← 告诉框架：这个类对应 user 表
public class User {
    @TableId(type = IdType.AUTO)
    private Long id;        // ← 主键自增
    private String username;
    private String password;   // 存的是密文
    private String email;
    private String phone;
    private String role;
    private Integer status;
    ...
}
```

**这些注解不是给人看的，是给 MyBatis-Plus 拼 SQL 用的**。

那 `findByEmail` 的 SQL 在哪？在 `UserServiceImpl` 里，用 `QueryWrapper` 现拼：

```java
public User findByEmail(String email) {
    return userMapper.selectOne(new QueryWrapper<User>().eq("email", email));
}
```

→ 等价 `SELECT * FROM user WHERE email = ? LIMIT 1`

---

## 6 · 整条链路串一遍

```
POST /auth/login   {"email":"a@b.com","password":"123456"}
  ↓ security/JwtAuthorizationFilter        放行（登录接口不需要令牌）
  ↓ AuthController.login                   @PostMapping 匹配上
  ↓   @RequestBody                        JSON → UserLoginDTO
  ↓   @Valid                              @NotBlank/@Email 不通过就 400，到此为止
  ↓ UserServiceImpl.login
  ↓   findByEmail → UserMapper.selectOne → SELECT * FROM user WHERE email=?
  ↓   status 检查 → passwordEncoder.matches → jwtUtil.generateToken
  ↓ 返回 token（String）
  ↓ AuthController 再查一次 findByEmail 拿完整 User      ← 注意：查了两遍
  ↓ buildUserPayload → {token, userId, username, email, phone, avatar, role}
  ↓ ResponseEntity.ok → JSON 200
```

⭐ 一个顺手发现的小瑕疵：**登录时查了两次数据库**（`login` 里查一次，Controller 里又 `findByEmail` 一次）。正确做法是让 `login` 返回一个包含 user + token 的对象。这类"多查一次"在代码 review 里是典型的可优化点。

---

## 7 · 和手册其他条的对应

| 本条内容 | 对应手册 |
|---|---|
| `/auth` + `/login` 拼成 `/auth/login` | 03 |
| `userService` 变量谁赋的值（`@Autowired`） | 01 |
| `UserMapper` 为什么空的 | 02 |
| `@RequestBody` + `@Valid` | 04（本条已覆盖） |
| `GlobalExceptionHandler` 接住 `BusinessException` | 05（待讲） |
| `ApiResponse<T>` / `ResponseEntity` 状态码 | 06（待讲） |
